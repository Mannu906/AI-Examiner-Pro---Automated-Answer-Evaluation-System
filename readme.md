# 🎓 AI Examiner Pro - Automated Answer Evaluation System

An intelligent, production-ready examination system that uses Google Gemini AI to automatically evaluate student answers against model answers, providing detailed feedback, marks, and suggestions for improvement.

[![React](https://img.shields.io/badge/React-18.2.0-blue.svg)](https://reactjs.org/)
[![Flask](https://img.shields.io/badge/Flask-3.0-green.svg)](https://flask.palletsprojects.com/)
[![MongoDB](https://img.shields.io/badge/MongoDB-7.0-green.svg)](https://www.mongodb.com/)
[![Google Gemini](https://img.shields.io/badge/Google%20Gemini-AI-orange.svg)](https://ai.google.dev/)

## 📋 Table of Contents
- [Features](#features)
- [Architecture](#architecture)
- [Installation](#installation)
- [Configuration](#configuration)
- [Deployment](#deployment)
- [DevOps & CI/CD](#devops--cicd)

## ✨ Features

### Core Functionality
- **AI-Powered Evaluation**: Uses Google Gemini AI for intelligent answer assessment
- **PDF & Image Support**: Upload and process PDF/Images for student answers
- **OCR Integration**: Extract handwritten text from images using Gemini vision API 
- **Detailed Analysis**: Comprehensive feedback with strengths and improvement areas

### Security & Authentication
- **JWT Authentication**: Secure login/register with short-lived access tokens and refresh tokens.
- **Role-Based Access Control (RBAC)**: Distinct permissions for Admin, Teacher, and Student.
- **Rate Limiting**: Protects API endpoints against brute force and DDoS.
- **Password Hashing**: Secure storage using bcrypt.

### Modern User Interface
- **Glassmorphism Design**: Beautiful, modern frosted glass UI components.
- **Dark / Light Mode**: Dynamic theme switching.
- **Analytics Dashboard**: Interactive charts (Recharts) for performance tracking.
- **Notifications Engine**: Real-time alerts via UI dropdown and automated Email alerts.

## 🛠️ Architecture

### Frontend
- **React 18.2** - UI framework
- **Recharts** - Analytics data visualization
- **Axios** - HTTP client with JWT interceptors
- **Vanilla CSS** - Design system with CSS variables

### Backend
- **Flask** - Python web framework
- **MongoDB** - NoSQL database for flexible document storage
- **Google Gemini AI** - Natural language processing and evaluation
- **Flask-JWT-Extended** - Authentication token management
- **Flask-Limiter** - Rate Limiting
- **Flask-Mail** - SMTP Email notifications

## 🚀 Installation (Local)

### Prerequisites
- Node.js (v18 or higher)
- Python 3.10+
- MongoDB (local or cloud instance)
- Google Gemini API Key

### 1. Backend Setup

```bash
cd backend
python -m venv venv
# Windows:
venv\Scripts\activate
# Install dependencies
pip install -r requirements.txt
```

Create a `.env` file in the `backend` directory (Use `.env.example` as a template).

```bash
python app.py
```

### 2. Frontend Setup

```bash
cd frontend
npm install
npm start
```

## 🐳 Deployment (Docker)

The project includes a complete Docker Compose setup for easy production deployment.

1. Ensure `.env` is properly configured in the root directory.
2. Run the following command:

```bash
docker-compose up --build -d
```
This will spin up:
- MongoDB Container
- Flask Backend Container (Port 5000)
- React Frontend Container (Port 80)

## ⚙️ CI/CD pipeline

A GitHub Actions pipeline is included (`.github/workflows/ci.yml`). On every push to `main`:
1. It validates Python syntax and backend dependencies.
2. It builds the React frontend.
3. It verifies the Docker image builds successfully.

## 📖 API Documentation

Please refer to `API_DOCS.md` for a comprehensive list of endpoints, request bodies, and authentication headers.
