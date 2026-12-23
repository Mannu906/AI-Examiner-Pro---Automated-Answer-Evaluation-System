from flask import Flask, request, jsonify
from flask_cors import CORS
from flask_jwt_extended import JWTManager, jwt_required, get_jwt_identity, get_jwt
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

from config import Config
from utils.pdf_processor import PDFProcessor
from utils.gemini_service import GeminiService
from utils.db_connection import db_connection
from utils.email_service import mail, EmailService
from utils.auth_middleware import admin_required, teacher_required, role_required

from models.teacher import Teacher
from models.student import Student
from models.evaluation import Evaluation
from models.user import User
from models.notification import Notification

from auth import auth_bp

from bson import ObjectId
import os
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)
app.config.from_object(Config)

# Configure CORS
cors_origins = list({
    'http://localhost:3000',
    'http://127.0.0.1:3000',
    'http://127.0.0.1:5000',
    'http://localhost:5000',
    Config.FRONTEND_URL
})
CORS(app, origins=cors_origins)

# Ensure upload folder exists (needed under Gunicorn as well as dev server)
os.makedirs(Config.UPLOAD_FOLDER, exist_ok=True)
app.config['MAX_CONTENT_LENGTH'] = Config.MAX_FILE_SIZE

# Initialize Extensions
jwt = JWTManager(app)
mail.init_app(app)

limiter = Limiter(
    get_remote_address,
    app=app,
    default_limits=[Config.RATELIMIT_DEFAULT],
    storage_uri="memory://"
)

# Register Blueprints (apply rate limit before registering)
limiter.limit(Config.RATELIMIT_AUTH)(auth_bp)
app.register_blueprint(auth_bp)

# Initialize services
pdf_processor = PDFProcessor()
gemini_service = GeminiService(Config.GEMINI_API_KEY)

# Helper function to serialize MongoDB documents
def serialize_doc(doc):
    """Convert MongoDB document to JSON serializable format"""
    if doc is None:
        return None
    if isinstance(doc, list):
        return [serialize_doc(item) for item in doc]
    if isinstance(doc, ObjectId):
        return str(doc)
    if isinstance(doc, dict):
        return {k: serialize_doc(v) for k, v in doc.items()}
    return doc

def _get_student_eval_ids(user_or_student_id):
    """Resolve evaluation student_id values for either a Student _id or a User _id."""
    ids = {user_or_student_id}
    user = User.find_by_id(user_or_student_id)
    if user and user.get('email'):
        student = Student.find_by_email(user['email'])
        if student:
            ids.add(str(student['_id']))
    return list(ids)

def _parse_limit(raw_value, default=20, maximum=100):
    try:
        limit = int(raw_value)
        return max(1, min(limit, maximum))
    except (TypeError, ValueError):
        return default

@app.route('/', methods=['GET'])
def root():
    return jsonify({
        'message': 'AI Examiner Pro API',
        'version': '2.0',
        'health_check': '/api/health'
    })

@app.route('/api/health', methods=['GET'])
def health_check():
    try:
        db_connection.get_db().command('ping')
        db_status = 'connected'
    except Exception as e:
        db_status = f'disconnected: {str(e)}'
    return jsonify({
        'status': 'healthy',
        'database': db_status
    })

# ==================== NOTIFICATIONS ====================
@app.route('/api/notifications', methods=['GET'])
@jwt_required()
def get_notifications():
    user_id = get_jwt_identity()
    unread_only = request.args.get('unread_only', 'false').lower() == 'true'
    limit = _parse_limit(request.args.get('limit', 50), default=50)
    
    notifications = Notification.get_by_user(user_id, limit, unread_only)
    unread_count = Notification.get_unread_count(user_id)
    
    return jsonify({
        'success': True,
        'notifications': serialize_doc(notifications),
        'unread_count': unread_count
    })

@app.route('/api/notifications/<notification_id>/read', methods=['PUT'])
@jwt_required()
def mark_notification_read(notification_id):
    user_id = get_jwt_identity()
    result = Notification.mark_as_read(notification_id, user_id)
    if result is None:
        return jsonify({'error': 'Invalid notification ID'}), 400
    return jsonify({'success': True})

@app.route('/api/notifications/read-all', methods=['PUT'])
@jwt_required()
def mark_all_notifications_read():
    user_id = get_jwt_identity()
    Notification.mark_all_as_read(user_id)
    return jsonify({'success': True})

# ==================== ADMIN / ANALYTICS ====================
@app.route('/api/analytics/dashboard', methods=['GET'])
@jwt_required()
def get_dashboard_stats():
    """Get statistics for dashboard based on role"""
    user_id = get_jwt_identity()
    claims = get_jwt()
    role = claims.get('role')
    
    if role == 'student':
        student_ids = _get_student_eval_ids(user_id)
        eval_query = {'student_id': {'$in': student_ids}}
        eval_count = Evaluation.get_collection().count_documents(eval_query)
        evals_for_trend = list(
            Evaluation.get_collection()
            .find(eval_query, {'percentage': 1, 'created_at': 1})
            .sort('created_at', 1)
            .limit(200)
        )
    else:
        eval_count = Evaluation.get_collection().count_documents({})
        evals_for_trend = list(
            Evaluation.get_collection()
            .find({}, {'percentage': 1, 'created_at': 1})
            .sort('created_at', 1)
            .limit(200)
        )

    # Build monthly performance trend from real evaluations
    monthly = {}
    for ev in evals_for_trend:
        created = ev.get('created_at')
        if not created:
            continue
        label = created.strftime('%b %Y')
        bucket = monthly.setdefault(label, {'sum': 0.0, 'count': 0})
        bucket['sum'] += float(ev.get('percentage') or 0)
        bucket['count'] += 1

    performance_data = [
        {
            'name': label,
            'avgScore': round(vals['sum'] / vals['count'], 1) if vals['count'] else 0,
            'evaluations': vals['count']
        }
        for label, vals in monthly.items()
    ]

    stats = {
        'total_evaluations': eval_count,
        'total_teachers': Teacher.get_collection().count_documents({}),
        'total_students': Student.get_collection().count_documents({})
    }
    
    if role == 'admin':
        stats['total_users'] = User.count()
        
    return jsonify({'success': True, 'stats': stats, 'performance_data': performance_data})

@app.route('/api/admin/users', methods=['GET'])
@jwt_required()
@admin_required()
def get_all_users():
    users = User.get_all()
    return jsonify({'success': True, 'users': serialize_doc(users)})

# ==================== TEACHER ROUTES ====================
@app.route('/api/teachers', methods=['POST'])
@jwt_required()
@admin_required()
def create_teacher():
    try:
        data = request.get_json(silent=True) or {}
        name, email, subject = data.get('name'), data.get('email'), data.get('subject')
        if not name or not email:
            return jsonify({'error': 'Name and email required'}), 400
        if Teacher.find_by_email(email):
            return jsonify({'error': 'Teacher with email exists'}), 400
            
        teacher = Teacher.create(name, email, subject)
        return jsonify({'success': True, 'teacher': serialize_doc(teacher)}), 201
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/teachers', methods=['GET'])
@jwt_required()
def get_all_teachers():
    teachers = Teacher.get_all()
    return jsonify({'success': True, 'teachers': serialize_doc(teachers)})

@app.route('/api/teachers/<teacher_id>', methods=['GET'])
@jwt_required()
def get_teacher(teacher_id):
    teacher = Teacher.find_by_id(teacher_id)
    if not teacher:
        return jsonify({'error': 'Teacher not found'}), 404
    return jsonify({'success': True, 'teacher': serialize_doc(teacher)})

@app.route('/api/teachers/<teacher_id>', methods=['DELETE'])
@jwt_required()
@admin_required()
def delete_teacher(teacher_id):
    try:
        result = Teacher.delete(teacher_id)
        if result is None:
            return jsonify({'error': 'Invalid teacher ID'}), 400
        if result.deleted_count == 0:
            return jsonify({'error': 'Teacher not found'}), 404
        return jsonify({'success': True, 'message': 'Deleted'})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

# ==================== STUDENT ROUTES ====================
@app.route('/api/students', methods=['POST'])
@jwt_required()
@teacher_required()
def create_student():
    try:
        data = request.get_json(silent=True) or {}
        name, email, roll_number, class_name = data.get('name'), data.get('email'), data.get('roll_number'), data.get('class')
        if not name or not email:
            return jsonify({'error': 'Name and email required'}), 400
        if Student.find_by_email(email):
            return jsonify({'error': 'Student exists'}), 400
            
        student = Student.create(name, email, roll_number, class_name)
        return jsonify({'success': True, 'student': serialize_doc(student)}), 201
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/students', methods=['GET'])
@jwt_required()
def get_all_students():
    students = Student.get_all()
    return jsonify({'success': True, 'students': serialize_doc(students)})

@app.route('/api/students/<student_id>', methods=['GET'])
@jwt_required()
def get_student(student_id):
    student = Student.find_by_id(student_id)
    if not student:
        return jsonify({'error': 'Student not found'}), 404
    return jsonify({'success': True, 'student': serialize_doc(student)})

@app.route('/api/students/<student_id>/statistics', methods=['GET'])
@jwt_required()
def get_student_statistics(student_id):
    stats = Evaluation.get_student_statistics(student_id)
    return jsonify({'success': True, 'statistics': serialize_doc(stats) or {
        'total_evaluations': 0,
        'average_marks': 0,
        'average_percentage': 0,
        'total_marks': 0,
        'max_possible_marks': 0
    }})

@app.route('/api/students/<student_id>', methods=['DELETE'])
@jwt_required()
@teacher_required()
def delete_student(student_id):
    try:
        result = Student.delete(student_id)
        if result is None:
            return jsonify({'error': 'Invalid student ID'}), 400
        if result.deleted_count == 0:
            return jsonify({'error': 'Student not found'}), 404
        return jsonify({'success': True, 'message': 'Deleted'})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

# ==================== EVALUATION ROUTES ====================
@app.route('/api/upload-model-answer', methods=['POST'])
@jwt_required()
@teacher_required()
def upload_model_answer():
    file_path = None
    try:
        if 'file' not in request.files:
            return jsonify({'error': 'No file'}), 400
        file = request.files['file']
        if not file.filename or not Config.allowed_file(file.filename):
            return jsonify({'error': 'Invalid file type. Allowed: pdf, png, jpg, jpeg'}), 400
        
        file_path = pdf_processor.save_uploaded_file(file, app.config['UPLOAD_FOLDER'])
        text = pdf_processor.extract_text_from_file(file_path, gemini_service)
        return jsonify({'success': True, 'model_answer': text})
    except Exception as e:
        logger.error(f"Model answer upload error: {e}")
        return jsonify({'error': str(e)}), 500
    finally:
        if file_path and os.path.exists(file_path):
            os.remove(file_path)

@app.route('/api/ocr-only', methods=['POST'])
@jwt_required()
def ocr_only():
    file_path = None
    try:
        if 'file' not in request.files:
            return jsonify({'error': 'No file'}), 400
        file = request.files['file']
        if not file.filename or not Config.allowed_file(file.filename):
            return jsonify({'error': 'Invalid file type. Allowed: pdf, png, jpg, jpeg'}), 400

        file_path = pdf_processor.save_uploaded_file(file, app.config['UPLOAD_FOLDER'])
        text = pdf_processor.extract_text_from_file(file_path, gemini_service)
        return jsonify({'success': True, 'extracted_text': text})
    except Exception as e:
        logger.error(f"OCR error: {e}")
        return jsonify({'error': str(e)}), 500
    finally:
        if file_path and os.path.exists(file_path):
            os.remove(file_path)

@app.route('/api/evaluate-answer', methods=['POST'])
@jwt_required()
@teacher_required()
def evaluate_answer():
    student_file_path = None
    try:
        if 'student_file' not in request.files:
            return jsonify({'error': 'No file'}), 400
        
        student_file = request.files['student_file']
        if not student_file.filename or not Config.allowed_file(student_file.filename):
            return jsonify({'error': 'Invalid file type. Allowed: pdf, png, jpg, jpeg'}), 400

        model_answer = (request.form.get('model_answer') or '').strip()
        if not model_answer:
            return jsonify({'error': 'Model answer is required'}), 400

        try:
            max_marks = int(request.form.get('max_marks', 0))
        except (TypeError, ValueError):
            return jsonify({'error': 'Invalid max_marks value'}), 400
        if max_marks <= 0:
            return jsonify({'error': 'max_marks must be greater than 0'}), 400

        question = request.form.get('question', '')
        teacher_id = request.form.get('teacher_id')
        student_id = request.form.get('student_id')
        
        teacher_name, student_name, student_email, student_rollno = 'Unknown', 'Unknown', None, 'N/A'
        
        if teacher_id:
            t = Teacher.find_by_id(teacher_id)
            if t:
                teacher_name = t.get('name', 'Unknown')
        if student_id:
            s = Student.find_by_id(student_id)
            if s:
                student_name = s.get('name', 'Unknown')
                student_rollno = s.get('roll_number', 'N/A')
                student_email = s.get('email')
                
        student_file_path = pdf_processor.save_uploaded_file(student_file, app.config['UPLOAD_FOLDER'])
        student_text = pdf_processor.extract_text_from_file(student_file_path, gemini_service, max_pages=5)
            
        evaluation_result = gemini_service.evaluate_answer(student_text, model_answer, max_marks, question)
        
        evaluation_doc = Evaluation.create(
            teacher_id=teacher_id, student_id=student_id, question=question,
            model_answer=model_answer, student_answer=student_file.filename,
            extracted_text=student_text, max_marks=max_marks,
            evaluation_result=evaluation_result, teacher_name=teacher_name,
            student_name=student_name, student_rollno=student_rollno
        )
        
        evaluation_result['extracted_text'] = student_text
        evaluation_result['evaluation_id'] = str(evaluation_doc['_id'])
        evaluation_result['max_marks'] = max_marks
        
        # Create notification for current user
        current_user_id = get_jwt_identity()
        Notification.create(
            user_id=current_user_id,
            title="Evaluation Completed",
            message=f"Evaluation for {student_name} is complete.",
            type="success",
            link=f"/results/{evaluation_result['evaluation_id']}"
        )
        
        # If student exists as a User in the system, notify them too
        if student_email:
            student_user = User.find_by_email(student_email)
            if student_user:
                Notification.create(
                    user_id=student_user['_id'],
                    title="New Evaluation Result",
                    message=f"Your answer has been evaluated by {teacher_name}.",
                    type="info",
                    link=f"/results/{evaluation_result['evaluation_id']}"
                )
                try:
                    EmailService.send_evaluation_complete(
                        student_user['email'], 
                        student_name, 
                        evaluation_result.get('marks_awarded', 0), 
                        max_marks
                    )
                except Exception as e:
                    logger.error(f"Email error: {e}")
        
        return jsonify({'success': True, 'evaluation': evaluation_result})
        
    except Exception as e:
        logger.error(f"Eval error: {e}")
        return jsonify({'error': str(e)}), 500
    finally:
        if student_file_path and os.path.exists(student_file_path):
            os.remove(student_file_path)

@app.route('/api/evaluations', methods=['GET'])
@jwt_required()
def get_all_evaluations():
    claims = get_jwt()
    if claims.get('role') == 'student':
        student_ids = _get_student_eval_ids(get_jwt_identity())
        evaluations = list(
            Evaluation.get_collection()
            .find({'student_id': {'$in': student_ids}})
            .sort('created_at', -1)
        )
    else:
        evaluations = Evaluation.get_all()
    return jsonify([serialize_doc(e) for e in evaluations] if evaluations else [])

@app.route('/api/evaluations/recent', methods=['GET'])
@jwt_required()
def get_recent_evaluations():
    limit = _parse_limit(request.args.get('limit', 20), default=20)
    claims = get_jwt()
    if claims.get('role') == 'student':
        student_ids = _get_student_eval_ids(get_jwt_identity())
        evaluations = list(
            Evaluation.get_collection()
            .find({'student_id': {'$in': student_ids}})
            .sort('created_at', -1)
            .limit(limit)
        )
    else:
        evaluations = Evaluation.get_recent_evaluations(limit=limit)
    return jsonify({'success': True, 'evaluations': serialize_doc(evaluations)})

@app.route('/api/evaluations/student/<student_id>', methods=['GET'])
@jwt_required()
def get_student_evaluations(student_id):
    limit = _parse_limit(request.args.get('limit', 10), default=10)
    student_ids = _get_student_eval_ids(student_id)
    evaluations = list(
        Evaluation.get_collection()
        .find({'student_id': {'$in': student_ids}})
        .sort('created_at', -1)
        .limit(limit)
    )
    return jsonify({'success': True, 'evaluations': serialize_doc(evaluations)})

@app.route('/api/evaluations/teacher/<teacher_id>', methods=['GET'])
@jwt_required()
def get_teacher_evaluations(teacher_id):
    limit = _parse_limit(request.args.get('limit', 10), default=10)
    evaluations = Evaluation.find_by_teacher(teacher_id, limit=limit)
    return jsonify({'success': True, 'evaluations': serialize_doc(evaluations)})

@app.route('/api/evaluations/<evaluation_id>', methods=['GET'])
@jwt_required()
def get_evaluation(evaluation_id):
    evaluation = Evaluation.find_by_id(evaluation_id)
    if not evaluation:
        return jsonify({'error': 'Not found'}), 404
    return jsonify({'success': True, 'evaluation': serialize_doc(evaluation)})

@app.route('/api/evaluations/<evaluation_id>', methods=['DELETE'])
@jwt_required()
@teacher_required()
def delete_evaluation(evaluation_id):
    result = Evaluation.delete(evaluation_id)
    if result is None:
        return jsonify({'error': 'Invalid evaluation ID'}), 400
    if result.deleted_count == 0:
        return jsonify({'error': 'Not found'}), 404
    return jsonify({'success': True})

if __name__ == '__main__':
    required_vars = ['GEMINI_API_KEY', 'MONGO_URI', 'JWT_SECRET_KEY']
    missing = [v for v in required_vars if not os.getenv(v)]
    if missing:
        logger.error(f"Missing env vars: {', '.join(missing)}")
        raise RuntimeError("Missing configuration")
        
    os.makedirs(Config.UPLOAD_FOLDER, exist_ok=True)
    
    try:
        db_connection.connect()
        logger.info("Database connected")
        app.run(debug=True, host='0.0.0.0', port=5000)
    finally:
        db_connection.close()
