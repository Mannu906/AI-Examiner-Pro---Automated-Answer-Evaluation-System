from flask import Blueprint, request, jsonify
from flask_jwt_extended import (
    create_access_token,
    create_refresh_token,
    jwt_required,
    get_jwt_identity,
    get_jwt
)
from models.user import User
from models.notification import Notification
from utils.email_service import EmailService
import logging

logger = logging.getLogger(__name__)

auth_bp = Blueprint('auth', __name__, url_prefix='/api/auth')

@auth_bp.route('/register', methods=['POST'])
def register():
    """Register a new user"""
    try:
        data = request.get_json(silent=True) or {}
        name = (data.get('name') or '').strip()
        email = (data.get('email') or '').strip().lower()
        password = data.get('password') or ''
        role = data.get('role', 'student')
        
        if not name or not email or not password:
            return jsonify({'error': 'Name, email and password are required'}), 400

        if role not in ('student', 'teacher'):
            return jsonify({'error': 'Invalid role. Choose from: student, teacher'}), 400
            
        if len(password) < 6:
            return jsonify({'error': 'Password must be at least 6 characters long'}), 400
            
        # Check if user exists
        existing = User.find_by_email(email)
        if existing:
            return jsonify({'error': 'Email is already registered'}), 400
            
        # Create user
        user = User.create(
            name=name,
            email=email,
            password=password,
            role=role,
            phone=data.get('phone', ''),
            institution=data.get('institution', '')
        )
        
        # Create welcome notification
        Notification.create(
            user_id=user['_id'],
            title="Welcome to AI Examiner Pro!",
            message=f"Hello {name}, your {role} account has been created successfully.",
            type="success"
        )
        
        # Send welcome email (asynchronously or fire-and-forget in production)
        try:
            EmailService.send_welcome_email(email, name, role)
        except Exception as e:
            logger.error(f"Could not send welcome email: {e}")
        
        return jsonify({
            'success': True,
            'message': 'Registration successful',
            'user': User.safe_doc(user)
        }), 201
        
    except ValueError as ve:
        return jsonify({'error': str(ve)}), 400
    except Exception as e:
        logger.error(f"Registration error: {e}")
        return jsonify({'error': 'Internal server error during registration'}), 500

@auth_bp.route('/login', methods=['POST'])
def login():
    """Login and get JWT tokens"""
    try:
        data = request.get_json(silent=True) or {}
        email = (data.get('email') or '').strip().lower()
        password = data.get('password') or ''
        
        if not email or not password:
            return jsonify({'error': 'Email and password are required'}), 400
            
        user = User.find_by_email(email)
        
        if not user or not User.verify_password(password, user['password']):
            return jsonify({'error': 'Invalid email or password'}), 401
            
        if not user.get('is_active', True):
            return jsonify({'error': 'Your account has been deactivated. Please contact support.'}), 403
            
        # Update last login
        User.update_last_login(str(user['_id']))
        
        # Create tokens
        additional_claims = {'role': user['role']}
        access_token = create_access_token(identity=str(user['_id']), additional_claims=additional_claims)
        refresh_token = create_refresh_token(identity=str(user['_id']), additional_claims=additional_claims)
        
        return jsonify({
            'success': True,
            'access_token': access_token,
            'refresh_token': refresh_token,
            'user': User.safe_doc(user)
        }), 200
        
    except Exception as e:
        logger.error(f"Login error: {e}")
        return jsonify({'error': 'Internal server error during login'}), 500

@auth_bp.route('/refresh', methods=['POST'])
@jwt_required(refresh=True)
def refresh():
    """Refresh access token"""
    try:
        current_user_id = get_jwt_identity()
        claims = get_jwt()
        role = claims.get('role', 'student')
        
        additional_claims = {'role': role}
        new_access_token = create_access_token(identity=current_user_id, additional_claims=additional_claims)
        
        return jsonify({
            'success': True,
            'access_token': new_access_token
        }), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@auth_bp.route('/me', methods=['GET'])
@jwt_required()
def get_me():
    """Get current logged in user details"""
    try:
        current_user_id = get_jwt_identity()
        user = User.find_by_id(current_user_id)
        
        if not user:
            return jsonify({'error': 'User not found'}), 404
            
        return jsonify({
            'success': True,
            'user': User.safe_doc(user)
        }), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500
