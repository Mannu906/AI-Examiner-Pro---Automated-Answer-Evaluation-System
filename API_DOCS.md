# 🎓 AI Examiner Pro - API Documentation

Base URL: `http://127.0.0.1:5000/api`

## Authentication

All protected endpoints require a JWT token in the Authorization header:
`Authorization: Bearer <your_access_token>`

### 1. Register User
- **URL**: `/auth/register`
- **Method**: `POST`
- **Body**:
  ```json
  {
    "name": "John Doe",
    "email": "john@example.com",
    "password": "securepassword",
    "role": "student" // or "teacher", "admin"
  }
  ```
- **Success Response**: `201 Created`

### 2. Login
- **URL**: `/auth/login`
- **Method**: `POST`
- **Body**:
  ```json
  {
    "email": "john@example.com",
    "password": "securepassword"
  }
  ```
- **Success Response**: `200 OK` (Returns access_token and refresh_token)

### 3. Get Current User
- **URL**: `/auth/me`
- **Method**: `GET`
- **Headers**: Requires Auth
- **Success Response**: `200 OK`

---

## Evaluations (Protected)

### 1. Evaluate Answer
- **URL**: `/evaluate-answer`
- **Method**: `POST`
- **Headers**: Requires Auth (Teacher/Admin only)
- **Content-Type**: `multipart/form-data`
- **Body Forms**:
  - `student_file`: File (PDF/Image)
  - `model_answer`: String
  - `max_marks`: Integer
  - `student_id`: String
  - `teacher_id`: String
- **Success Response**: `200 OK`

### 2. Get All Evaluations
- **URL**: `/evaluations`
- **Method**: `GET`
- **Headers**: Requires Auth

---

## Notifications (Protected)

### 1. Get Notifications
- **URL**: `/notifications`
- **Method**: `GET`
- **Headers**: Requires Auth
- **Query Params**: `unread_only=true/false`, `limit=50`

### 2. Mark as Read
- **URL**: `/notifications/<id>/read`
- **Method**: `PUT`
- **Headers**: Requires Auth

---

## Error Codes
- `400`: Bad Request (Missing fields)
- `401`: Unauthorized (Missing/Invalid Token)
- `403`: Forbidden (Insufficient Role)
- `404`: Not Found
- `429`: Too Many Requests (Rate limit exceeded)
- `500`: Internal Server Error
