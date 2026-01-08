from fastapi import FastAPI, APIRouter, HTTPException, Depends, status, UploadFile, File, Query
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.responses import StreamingResponse
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorGridFSBucket
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field, EmailStr, ConfigDict
from typing import List, Optional
import uuid
from datetime import datetime, timezone, timedelta
import bcrypt
import jwt
import secrets
import aiosmtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import io
from bson import ObjectId
import zipfile

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# GridFS for file storage
fs_bucket = None

# JWT Configuration
JWT_SECRET = os.environ.get('JWT_SECRET', 'default-secret-key')
JWT_ALGORITHM = os.environ.get('JWT_ALGORITHM', 'HS256')
JWT_EXPIRATION_HOURS = int(os.environ.get('JWT_EXPIRATION_HOURS', 24))

# SMTP Configuration
SMTP_HOST = os.environ.get('SMTP_HOST', 'smtp.gmail.com')
SMTP_PORT = int(os.environ.get('SMTP_PORT', 587))
SMTP_EMAIL = os.environ.get('SMTP_EMAIL', '')
SMTP_PASSWORD = os.environ.get('SMTP_PASSWORD', '')
ADMIN_EMAIL = os.environ.get('ADMIN_EMAIL', '')
FRONTEND_URL = os.environ.get('FRONTEND_URL', 'http://localhost:3000')

# Admin credentials (in production, use proper admin user management)
ADMIN_LOGIN_EMAIL = os.environ.get('ADMIN_LOGIN_EMAIL', 'preciseotaxservices@gmail.com')
ADMIN_PASSWORD = os.environ.get('ADMIN_PASSWORD', 'PreciseoAdmin2024!@')

# Create the main app
app = FastAPI(title="Preciseo Tax Services API")

# Create a router with the /api prefix
api_router = APIRouter(prefix="/api")

# Security
security = HTTPBearer(auto_error=False)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# ==================== MODELS ====================

class UserCreate(BaseModel):
    firstName: str
    lastName: str
    email: EmailStr
    phone: str
    timezone: str
    password: str

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class AdminLogin(BaseModel):
    email: str
    password: str

class UserResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    clientId: str
    firstName: str
    lastName: str
    email: str
    phone: str
    timezone: str
    isVerified: bool
    createdAt: datetime

class ClientListResponse(BaseModel):
    id: str
    clientId: str
    firstName: str
    lastName: str
    email: str
    phone: str
    timezone: str
    isVerified: bool
    createdAt: str
    documentCount: int = 0

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse

class AdminTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    isAdmin: bool = True

class MessageResponse(BaseModel):
    success: bool
    message: str

class EmailRequest(BaseModel):
    email: EmailStr

class ResetPasswordRequest(BaseModel):
    token: str
    password: str

class ChangePasswordRequest(BaseModel):
    currentPassword: str
    newPassword: str

class ChangePasswordOTPRequest(BaseModel):
    email: EmailStr

class VerifyOTPAndChangePassword(BaseModel):
    email: EmailStr
    otp: str
    newPassword: str

class ContactCreate(BaseModel):
    fullName: str
    phone: str
    email: EmailStr
    service: str
    message: str

class ContactResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    fullName: str
    phone: str
    email: str
    service: str
    message: str
    createdAt: datetime

class DocumentResponse(BaseModel):
    id: str
    name: str
    mimeType: str
    size: Optional[str] = None
    createdTime: Optional[str] = None
    source: str = "client"

class AdminDocumentResponse(BaseModel):
    id: str
    clientId: str
    clientName: str
    filename: str
    originalFilename: str
    mimeType: str
    size: int
    source: str
    createdAt: str

class UploadResponse(BaseModel):
    success: bool
    message: str
    uploadedFiles: List[str]
    fileCount: int

class DashboardStats(BaseModel):
    totalClients: int
    verifiedClients: int
    totalDocuments: int
    clientUploads: int
    preparerUploads: int
    recentActivity: List[dict]

# ==================== EMAIL SERVICE ====================

async def send_email(to_email: str, subject: str, html_content: str):
    """Send email using SMTP"""
    try:
        message = MIMEMultipart("alternative")
        message["From"] = f"Preciseo Tax Services <{SMTP_EMAIL}>"
        message["To"] = to_email
        message["Subject"] = subject
        
        html_part = MIMEText(html_content, "html")
        message.attach(html_part)
        
        await aiosmtplib.send(
            message,
            hostname=SMTP_HOST,
            port=SMTP_PORT,
            start_tls=True,
            username=SMTP_EMAIL,
            password=SMTP_PASSWORD,
        )
        logger.info(f"Email sent successfully to {to_email}")
        return True
    except Exception as e:
        logger.error(f"Failed to send email to {to_email}: {str(e)}")
        return False

def get_verification_email_html(name: str, token: str) -> str:
    verification_link = f"{FRONTEND_URL}/#/verify/{token}"
    return f"""
    <!DOCTYPE html>
    <html>
    <head>
        <style>
            body {{ font-family: Arial, sans-serif; line-height: 1.6; color: #333; }}
            .container {{ max-width: 600px; margin: 0 auto; padding: 20px; }}
            .header {{ background: #2E2759; color: white; padding: 30px; text-align: center; border-radius: 10px 10px 0 0; }}
            .content {{ background: #f9f9f9; padding: 30px; border-radius: 0 0 10px 10px; }}
            .button {{ display: inline-block; background: #E84545; color: white; padding: 15px 30px; text-decoration: none; border-radius: 8px; font-weight: bold; margin: 20px 0; }}
            .footer {{ text-align: center; margin-top: 20px; color: #666; font-size: 12px; }}
        </style>
    </head>
    <body>
        <div class="container">
            <div class="header">
                <h1>Welcome to Preciseo Tax Services</h1>
            </div>
            <div class="content">
                <h2>Hello {name},</h2>
                <p>Thank you for creating an account with Preciseo Tax Services Inc.</p>
                <p>Please verify your email address by clicking the button below:</p>
                <center><a href="{verification_link}" class="button">Verify Email Address</a></center>
                <p>This link will expire in 24 hours.</p>
                <p>Best regards,<br><strong>Preciseo Tax Services Team</strong></p>
            </div>
        </div>
    </body>
    </html>
    """

def get_admin_notification_html(user_data: dict) -> str:
    return f"""
    <!DOCTYPE html>
    <html>
    <head>
        <style>
            body {{ font-family: Arial, sans-serif; line-height: 1.6; color: #333; }}
            .container {{ max-width: 600px; margin: 0 auto; padding: 20px; }}
            .header {{ background: #2E2759; color: white; padding: 20px; text-align: center; border-radius: 10px 10px 0 0; }}
            .content {{ background: #f9f9f9; padding: 30px; border-radius: 0 0 10px 10px; }}
            .info-row {{ background: white; padding: 15px; margin: 10px 0; border-radius: 8px; border-left: 4px solid #E84545; }}
            .label {{ font-weight: bold; color: #2E2759; }}
        </style>
    </head>
    <body>
        <div class="container">
            <div class="header"><h2>🎉 New Client Registration</h2></div>
            <div class="content">
                <p>A new client has registered:</p>
                <div class="info-row"><span class="label">Name:</span> {user_data['firstName']} {user_data['lastName']}</div>
                <div class="info-row"><span class="label">Email:</span> {user_data['email']}</div>
                <div class="info-row"><span class="label">Phone:</span> {user_data['phone']}</div>
                <div class="info-row"><span class="label">Registered At:</span> {datetime.now().strftime('%B %d, %Y at %I:%M %p')}</div>
            </div>
        </div>
    </body>
    </html>
    """

def get_password_reset_email_html(name: str, token: str) -> str:
    reset_link = f"{FRONTEND_URL}/#/reset-password/{token}"
    return f"""
    <!DOCTYPE html>
    <html>
    <head>
        <style>
            body {{ font-family: Arial, sans-serif; line-height: 1.6; color: #333; }}
            .container {{ max-width: 600px; margin: 0 auto; padding: 20px; }}
            .header {{ background: #2E2759; color: white; padding: 30px; text-align: center; border-radius: 10px 10px 0 0; }}
            .content {{ background: #f9f9f9; padding: 30px; border-radius: 0 0 10px 10px; }}
            .button {{ display: inline-block; background: #E84545; color: white; padding: 15px 30px; text-decoration: none; border-radius: 8px; font-weight: bold; margin: 20px 0; }}
        </style>
    </head>
    <body>
        <div class="container">
            <div class="header"><h1>Password Reset Request</h1></div>
            <div class="content">
                <h2>Hello {name},</h2>
                <p>Click the button below to reset your password:</p>
                <center><a href="{reset_link}" class="button">Reset Password</a></center>
                <p><strong>This link will expire in 1 hour.</strong></p>
            </div>
        </div>
    </body>
    </html>
    """

def get_document_upload_notification_html(client_name: str, client_id: str, file_count: int, file_names: List[str]) -> str:
    files_list = "".join([f"<li>{fname}</li>" for fname in file_names])
    return f"""
    <!DOCTYPE html>
    <html>
    <head>
        <style>
            body {{ font-family: Arial, sans-serif; line-height: 1.6; color: #333; }}
            .container {{ max-width: 600px; margin: 0 auto; padding: 20px; }}
            .header {{ background: #2E2759; color: white; padding: 20px; text-align: center; border-radius: 10px 10px 0 0; }}
            .content {{ background: #f9f9f9; padding: 30px; border-radius: 0 0 10px 10px; }}
            .info-row {{ background: white; padding: 15px; margin: 10px 0; border-radius: 8px; border-left: 4px solid #E84545; }}
            .label {{ font-weight: bold; color: #2E2759; }}
        </style>
    </head>
    <body>
        <div class="container">
            <div class="header"><h2>📁 Client Documents Uploaded</h2></div>
            <div class="content">
                <div class="info-row"><span class="label">Client Name:</span> {client_name}</div>
                <div class="info-row"><span class="label">Client ID:</span> {client_id}</div>
                <div class="info-row"><span class="label">Documents:</span> {file_count}</div>
                <div class="info-row"><span class="label">Upload Time:</span> {datetime.now().strftime('%B %d, %Y at %I:%M %p')}</div>
                <div class="info-row"><span class="label">Files:</span><ul>{files_list}</ul></div>
            </div>
        </div>
    </body>
    </html>
    """

def get_contact_confirmation_html(name: str) -> str:
    return f"""
    <!DOCTYPE html>
    <html><body>
        <h2>Hello {name},</h2>
        <p>Thank you for contacting Preciseo Tax Services. We will get back to you shortly.</p>
        <p>Best regards,<br>Preciseo Tax Services Team</p>
    </body></html>
    """

def get_contact_admin_notification_html(contact_data: dict) -> str:
    return f"""
    <!DOCTYPE html>
    <html>
    <head>
        <style>
            .info-row {{ background: white; padding: 15px; margin: 10px 0; border-radius: 8px; border-left: 4px solid #E84545; }}
            .label {{ font-weight: bold; color: #2E2759; }}
        </style>
    </head>
    <body>
        <h2>📬 New Contact Form Submission</h2>
        <div class="info-row"><span class="label">Name:</span> {contact_data['fullName']}</div>
        <div class="info-row"><span class="label">Email:</span> {contact_data['email']}</div>
        <div class="info-row"><span class="label">Phone:</span> {contact_data['phone']}</div>
        <div class="info-row"><span class="label">Service:</span> {contact_data['service']}</div>
        <div class="info-row"><span class="label">Message:</span> {contact_data['message']}</div>
    </body>
    </html>
    """

# ==================== HELPER FUNCTIONS ====================

def generate_client_id() -> str:
    return f"PTX{secrets.token_hex(4).upper()}"

def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')

def verify_password(password: str, hashed: str) -> bool:
    return bcrypt.checkpw(password.encode('utf-8'), hashed.encode('utf-8'))

def create_token(user_id: str, is_admin: bool = False) -> str:
    payload = {
        "sub": user_id,
        "is_admin": is_admin,
        "exp": datetime.now(timezone.utc) + timedelta(hours=JWT_EXPIRATION_HOURS),
        "iat": datetime.now(timezone.utc)
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)

def decode_token(token: str) -> Optional[dict]:
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        return payload
    except jwt.ExpiredSignatureError:
        return None
    except jwt.InvalidTokenError:
        return None

async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    if not credentials:
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    payload = decode_token(credentials.credentials)
    if not payload:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    
    user = await db.users.find_one({"id": payload["sub"]}, {"_id": 0})
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    
    return user

async def get_admin_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    if not credentials:
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    payload = decode_token(credentials.credentials)
    if not payload:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    
    if not payload.get("is_admin"):
        raise HTTPException(status_code=403, detail="Admin access required")
    
    return payload

# Allowed file types
ALLOWED_EXTENSIONS = {'.pdf', '.doc', '.docx', '.jpg', '.jpeg', '.png'}
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB

def is_allowed_file(filename: str) -> bool:
    ext = Path(filename).suffix.lower()
    return ext in ALLOWED_EXTENSIONS

def get_mime_type(filename: str) -> str:
    ext = Path(filename).suffix.lower()
    mime_types = {
        '.pdf': 'application/pdf',
        '.doc': 'application/msword',
        '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        '.jpg': 'image/jpeg',
        '.jpeg': 'image/jpeg',
        '.png': 'image/png'
    }
    return mime_types.get(ext, 'application/octet-stream')

# ==================== AUTH ROUTES ====================

@api_router.post("/auth/signup", response_model=MessageResponse)
async def signup(user_data: UserCreate):
    existing = await db.users.find_one({"email": user_data.email})
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")
    
    verification_token = secrets.token_urlsafe(32)
    verification_expires = datetime.now(timezone.utc) + timedelta(hours=24)
    client_id = generate_client_id()
    
    while await db.users.find_one({"clientId": client_id}):
        client_id = generate_client_id()
    
    user_doc = {
        "id": str(uuid.uuid4()),
        "clientId": client_id,
        "firstName": user_data.firstName,
        "lastName": user_data.lastName,
        "email": user_data.email,
        "phone": user_data.phone,
        "timezone": user_data.timezone,
        "password": hash_password(user_data.password),
        "isVerified": False,
        "verificationToken": verification_token,
        "verificationExpires": verification_expires.isoformat(),
        "createdAt": datetime.now(timezone.utc).isoformat()
    }
    
    await db.users.insert_one(user_doc)
    
    await send_email(user_data.email, "Verify Your Email – Preciseo Tax Services",
                     get_verification_email_html(user_data.firstName, verification_token))
    await send_email(ADMIN_EMAIL, f"New Client Registration: {user_data.firstName} {user_data.lastName}",
                     get_admin_notification_html(user_data.model_dump()))
    
    logger.info(f"New user registered: {user_data.email} with Client ID: {client_id}")
    return MessageResponse(success=True, message="Registration successful. Please check your email to verify your account.")

@api_router.post("/auth/login", response_model=TokenResponse)
async def login(credentials: UserLogin):
    user = await db.users.find_one({"email": credentials.email}, {"_id": 0})
    
    if not user or not verify_password(credentials.password, user["password"]):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    
    if not user["isVerified"]:
        raise HTTPException(status_code=403, detail="UNVERIFIED")
    
    token = create_token(user["id"])
    
    user_response = UserResponse(
        id=user["id"], clientId=user.get("clientId", "N/A"),
        firstName=user["firstName"], lastName=user["lastName"],
        email=user["email"], phone=user["phone"], timezone=user["timezone"],
        isVerified=user["isVerified"],
        createdAt=datetime.fromisoformat(user["createdAt"]) if isinstance(user["createdAt"], str) else user["createdAt"]
    )
    
    return TokenResponse(access_token=token, user=user_response)

@api_router.post("/auth/verify/{token}", response_model=MessageResponse)
async def verify_email(token: str):
    user = await db.users.find_one({"verificationToken": token}, {"_id": 0})
    if not user:
        raise HTTPException(status_code=400, detail="Invalid or expired verification link")
    
    expires = datetime.fromisoformat(user["verificationExpires"]) if isinstance(user["verificationExpires"], str) else user["verificationExpires"]
    if datetime.now(timezone.utc) > expires.replace(tzinfo=timezone.utc):
        raise HTTPException(status_code=400, detail="Verification link has expired")
    
    await db.users.update_one({"id": user["id"]}, {"$set": {"isVerified": True}, "$unset": {"verificationToken": "", "verificationExpires": ""}})
    logger.info(f"User verified: {user['email']}")
    return MessageResponse(success=True, message="Email verified successfully")

@api_router.post("/auth/resend-verification", response_model=MessageResponse)
async def resend_verification(data: EmailRequest):
    user = await db.users.find_one({"email": data.email}, {"_id": 0})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if user["isVerified"]:
        raise HTTPException(status_code=400, detail="Account already verified")
    
    new_token = secrets.token_urlsafe(32)
    new_expires = datetime.now(timezone.utc) + timedelta(hours=24)
    await db.users.update_one({"id": user["id"]}, {"$set": {"verificationToken": new_token, "verificationExpires": new_expires.isoformat()}})
    await send_email(data.email, "Verify Your Email – Preciseo Tax Services", get_verification_email_html(user["firstName"], new_token))
    return MessageResponse(success=True, message="Verification email resent successfully")

@api_router.post("/auth/forgot-password", response_model=MessageResponse)
async def forgot_password(data: EmailRequest):
    user = await db.users.find_one({"email": data.email}, {"_id": 0})
    if not user:
        return MessageResponse(success=True, message="If that email exists, a reset link has been sent.")
    
    reset_token = secrets.token_urlsafe(32)
    reset_expires = datetime.now(timezone.utc) + timedelta(hours=1)
    await db.users.update_one({"id": user["id"]}, {"$set": {"resetToken": reset_token, "resetExpires": reset_expires.isoformat()}})
    await send_email(data.email, "Reset Your Password – Preciseo Tax Services", get_password_reset_email_html(user["firstName"], reset_token))
    return MessageResponse(success=True, message="If that email exists, a reset link has been sent.")

@api_router.post("/auth/reset-password", response_model=MessageResponse)
async def reset_password(data: ResetPasswordRequest):
    user = await db.users.find_one({"resetToken": data.token}, {"_id": 0})
    if not user:
        raise HTTPException(status_code=400, detail="Invalid or expired reset link")
    
    expires = datetime.fromisoformat(user["resetExpires"]) if isinstance(user["resetExpires"], str) else user["resetExpires"]
    if datetime.now(timezone.utc) > expires.replace(tzinfo=timezone.utc):
        raise HTTPException(status_code=400, detail="Reset link has expired")
    
    await db.users.update_one({"id": user["id"]}, {"$set": {"password": hash_password(data.password)}, "$unset": {"resetToken": "", "resetExpires": ""}})
    logger.info(f"Password reset for: {user['email']}")
    return MessageResponse(success=True, message="Password reset successfully")

@api_router.get("/auth/me", response_model=UserResponse)
async def get_me(user: dict = Depends(get_current_user)):
    return UserResponse(
        id=user["id"], clientId=user.get("clientId", "N/A"),
        firstName=user["firstName"], lastName=user["lastName"],
        email=user["email"], phone=user["phone"], timezone=user["timezone"],
        isVerified=user["isVerified"],
        createdAt=datetime.fromisoformat(user["createdAt"]) if isinstance(user["createdAt"], str) else user["createdAt"]
    )

# ==================== PASSWORD CHANGE WITH OTP ====================

def generate_otp() -> str:
    """Generate a 6-digit OTP"""
    return ''.join([str(secrets.randbelow(10)) for _ in range(6)])

def get_otp_email_html(name: str, otp: str) -> str:
    return f"""
    <!DOCTYPE html>
    <html>
    <head>
        <style>
            body {{ font-family: Arial, sans-serif; line-height: 1.6; color: #333; }}
            .container {{ max-width: 600px; margin: 0 auto; padding: 20px; }}
            .header {{ background: #2E2759; color: white; padding: 30px; text-align: center; border-radius: 10px 10px 0 0; }}
            .content {{ background: #f9f9f9; padding: 30px; border-radius: 0 0 10px 10px; }}
            .otp-box {{ background: #2E2759; color: white; font-size: 32px; letter-spacing: 8px; padding: 20px 30px; text-align: center; border-radius: 10px; margin: 20px 0; font-weight: bold; }}
            .footer {{ text-align: center; margin-top: 20px; color: #666; font-size: 12px; }}
        </style>
    </head>
    <body>
        <div class="container">
            <div class="header">
                <h1>Password Change Request</h1>
            </div>
            <div class="content">
                <h2>Hello {name},</h2>
                <p>You have requested to change your password. Use the OTP below to verify your identity:</p>
                <div class="otp-box">{otp}</div>
                <p><strong>This OTP will expire in 10 minutes.</strong></p>
                <p>If you did not request this, please ignore this email or contact support.</p>
                <p>Best regards,<br><strong>Preciseo Tax Services Team</strong></p>
            </div>
        </div>
    </body>
    </html>
    """

@api_router.post("/auth/request-password-change-otp", response_model=MessageResponse)
async def request_password_change_otp(data: ChangePasswordOTPRequest):
    """Request OTP for password change"""
    user = await db.users.find_one({"email": data.email}, {"_id": 0})
    if not user:
        # Don't reveal if email exists or not for security
        return MessageResponse(success=True, message="If this email is registered, you will receive an OTP.")
    
    otp = generate_otp()
    otp_expires = datetime.now(timezone.utc) + timedelta(minutes=10)
    
    await db.users.update_one(
        {"id": user["id"]},
        {"$set": {"passwordChangeOTP": otp, "passwordChangeOTPExpires": otp_expires.isoformat()}}
    )
    
    await send_email(
        data.email,
        "Password Change OTP – Preciseo Tax Services",
        get_otp_email_html(user["firstName"], otp)
    )
    
    logger.info(f"Password change OTP sent to: {data.email}")
    return MessageResponse(success=True, message="OTP sent to your email address.")

@api_router.post("/auth/verify-otp-change-password", response_model=MessageResponse)
async def verify_otp_and_change_password(data: VerifyOTPAndChangePassword):
    """Verify OTP and change password"""
    user = await db.users.find_one({"email": data.email}, {"_id": 0})
    if not user:
        raise HTTPException(status_code=400, detail="Invalid request")
    
    stored_otp = user.get("passwordChangeOTP")
    otp_expires = user.get("passwordChangeOTPExpires")
    
    if not stored_otp or not otp_expires:
        raise HTTPException(status_code=400, detail="No OTP request found. Please request a new OTP.")
    
    expires = datetime.fromisoformat(otp_expires) if isinstance(otp_expires, str) else otp_expires
    if datetime.now(timezone.utc) > expires.replace(tzinfo=timezone.utc):
        raise HTTPException(status_code=400, detail="OTP has expired. Please request a new OTP.")
    
    if data.otp != stored_otp:
        raise HTTPException(status_code=400, detail="Invalid OTP. Please try again.")
    
    # OTP is valid, change password
    await db.users.update_one(
        {"id": user["id"]},
        {
            "$set": {"password": hash_password(data.newPassword)},
            "$unset": {"passwordChangeOTP": "", "passwordChangeOTPExpires": ""}
        }
    )
    
    logger.info(f"Password changed via OTP for: {data.email}")
    return MessageResponse(success=True, message="Password changed successfully!")

# ==================== ADMIN AUTH ====================

@api_router.post("/admin/login", response_model=AdminTokenResponse)
async def admin_login(credentials: AdminLogin):
    if credentials.email != ADMIN_LOGIN_EMAIL or credentials.password != ADMIN_PASSWORD:
        raise HTTPException(status_code=401, detail="Invalid admin credentials")
    
    token = create_token("admin", is_admin=True)
    return AdminTokenResponse(access_token=token, isAdmin=True)

# ==================== ADMIN ROUTES ====================

@api_router.get("/admin/dashboard", response_model=DashboardStats)
async def admin_dashboard(admin: dict = Depends(get_admin_user)):
    """Get admin dashboard statistics"""
    total_clients = await db.users.count_documents({})
    verified_clients = await db.users.count_documents({"isVerified": True})
    total_documents = await db.documents.count_documents({})
    client_uploads = await db.documents.count_documents({"source": "client"})
    preparer_uploads = await db.documents.count_documents({"source": "preparer"})
    
    # Recent activity
    recent_docs = await db.documents.find({}, {"_id": 0}).sort("createdAt", -1).limit(10).to_list(10)
    recent_activity = []
    for doc in recent_docs:
        user = await db.users.find_one({"clientId": doc.get("clientId")}, {"_id": 0, "firstName": 1, "lastName": 1})
        client_name = f"{user['firstName']} {user['lastName']}" if user else "Unknown"
        recent_activity.append({
            "type": "document_upload",
            "clientName": client_name,
            "clientId": doc.get("clientId"),
            "filename": doc.get("originalFilename"),
            "source": doc.get("source"),
            "timestamp": doc.get("createdAt")
        })
    
    return DashboardStats(
        totalClients=total_clients,
        verifiedClients=verified_clients,
        totalDocuments=total_documents,
        clientUploads=client_uploads,
        preparerUploads=preparer_uploads,
        recentActivity=recent_activity
    )

@api_router.get("/admin/clients", response_model=List[ClientListResponse])
async def admin_list_clients(admin: dict = Depends(get_admin_user)):
    """List all clients with document counts"""
    clients = await db.users.find({}, {"_id": 0, "password": 0, "verificationToken": 0, "resetToken": 0}).sort("createdAt", -1).to_list(1000)
    
    result = []
    for client in clients:
        doc_count = await db.documents.count_documents({"clientId": client.get("clientId")})
        result.append(ClientListResponse(
            id=client["id"],
            clientId=client.get("clientId", "N/A"),
            firstName=client["firstName"],
            lastName=client["lastName"],
            email=client["email"],
            phone=client["phone"],
            timezone=client["timezone"],
            isVerified=client["isVerified"],
            createdAt=client["createdAt"],
            documentCount=doc_count
        ))
    
    return result

@api_router.delete("/admin/clients/{client_id}", response_model=MessageResponse)
async def admin_delete_client(client_id: str, admin: dict = Depends(get_admin_user)):
    """Delete a client and all their documents"""
    global fs_bucket
    
    # Find user by clientId or by id
    user = await db.users.find_one({"clientId": client_id}, {"_id": 0})
    if not user:
        user = await db.users.find_one({"id": client_id}, {"_id": 0})
    
    if not user:
        raise HTTPException(status_code=404, detail="Client not found")
    
    user_client_id = user.get("clientId")
    user_id = user["id"]
    
    # Delete all documents from GridFS
    if fs_bucket is None:
        fs_bucket = AsyncIOMotorGridFSBucket(db)
    
    docs = await db.documents.find({"clientId": user_client_id}, {"_id": 0, "gridfsId": 1}).to_list(1000)
    for doc in docs:
        try:
            await fs_bucket.delete(doc["gridfsId"])
        except Exception as e:
            logger.warning(f"Failed to delete GridFS file: {e}")
    
    # Delete document records
    await db.documents.delete_many({"clientId": user_client_id})
    
    # Delete user
    await db.users.delete_one({"id": user_id})
    
    logger.info(f"Admin deleted client: {user['email']} ({user_client_id})")
    return MessageResponse(success=True, message=f"Client {user['firstName']} {user['lastName']} and all their documents have been deleted.")

@api_router.get("/admin/clients/{client_id}/documents", response_model=List[AdminDocumentResponse])
async def admin_list_client_documents(client_id: str, admin: dict = Depends(get_admin_user)):
    """List all documents for a specific client"""
    user = await db.users.find_one({"clientId": client_id}, {"_id": 0})
    if not user:
        raise HTTPException(status_code=404, detail="Client not found")
    
    docs = await db.documents.find({"clientId": client_id}, {"_id": 0}).sort("createdAt", -1).to_list(1000)
    client_name = f"{user['firstName']} {user['lastName']}"
    
    return [
        AdminDocumentResponse(
            id=doc["id"],
            clientId=doc["clientId"],
            clientName=client_name,
            filename=doc["filename"],
            originalFilename=doc["originalFilename"],
            mimeType=doc.get("mimeType", ""),
            size=doc.get("size", 0),
            source=doc.get("source", "client"),
            createdAt=doc.get("createdAt", "")
        )
        for doc in docs
    ]

@api_router.get("/admin/documents", response_model=List[AdminDocumentResponse])
async def admin_list_all_documents(
    admin: dict = Depends(get_admin_user),
    source: Optional[str] = Query(None, description="Filter by source: client or preparer"),
    client_id: Optional[str] = Query(None, description="Filter by client ID")
):
    """List all documents with optional filters"""
    query = {}
    if source:
        query["source"] = source
    if client_id:
        query["clientId"] = client_id
    
    docs = await db.documents.find(query, {"_id": 0}).sort("createdAt", -1).to_list(1000)
    
    result = []
    for doc in docs:
        user = await db.users.find_one({"clientId": doc.get("clientId")}, {"_id": 0, "firstName": 1, "lastName": 1})
        client_name = f"{user['firstName']} {user['lastName']}" if user else "Unknown"
        result.append(AdminDocumentResponse(
            id=doc["id"],
            clientId=doc.get("clientId", ""),
            clientName=client_name,
            filename=doc.get("filename", ""),
            originalFilename=doc.get("originalFilename", ""),
            mimeType=doc.get("mimeType", ""),
            size=doc.get("size", 0),
            source=doc.get("source", "client"),
            createdAt=doc.get("createdAt", "")
        ))
    
    return result

@api_router.get("/admin/documents/download/{file_id}")
async def admin_download_document(file_id: str, admin: dict = Depends(get_admin_user)):
    """Admin download any document"""
    global fs_bucket
    
    doc = await db.documents.find_one({"id": file_id})
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    
    if fs_bucket is None:
        fs_bucket = AsyncIOMotorGridFSBucket(db)
    
    try:
        grid_out = await fs_bucket.open_download_stream(doc["gridfsId"])
        content = await grid_out.read()
        
        return StreamingResponse(
            io.BytesIO(content),
            media_type=doc.get("mimeType", "application/octet-stream"),
            headers={"Content-Disposition": f"attachment; filename=\"{doc['originalFilename']}\""}
        )
    except Exception as e:
        logger.error(f"Failed to download file: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to download document")

@api_router.get("/admin/clients/{client_id}/export")
async def admin_export_client_documents(client_id: str, admin: dict = Depends(get_admin_user)):
    """Export all documents for a client as ZIP"""
    global fs_bucket
    
    user = await db.users.find_one({"clientId": client_id}, {"_id": 0})
    if not user:
        raise HTTPException(status_code=404, detail="Client not found")
    
    docs = await db.documents.find({"clientId": client_id}, {"_id": 0}).to_list(1000)
    if not docs:
        raise HTTPException(status_code=404, detail="No documents found for this client")
    
    if fs_bucket is None:
        fs_bucket = AsyncIOMotorGridFSBucket(db)
    
    # Create ZIP in memory
    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zf:
        for doc in docs:
            try:
                grid_out = await fs_bucket.open_download_stream(doc["gridfsId"])
                content = await grid_out.read()
                
                # Organize by source folder
                folder = "Client_Uploads" if doc.get("source") == "client" else "From_Preparer"
                filepath = f"{folder}/{doc['originalFilename']}"
                zf.writestr(filepath, content)
            except Exception as e:
                logger.error(f"Error adding file to ZIP: {str(e)}")
    
    zip_buffer.seek(0)
    client_name = f"{user['firstName']}_{user['lastName']}"
    filename = f"CLIENT_{client_id}_{client_name}_documents.zip"
    
    return StreamingResponse(
        zip_buffer,
        media_type="application/zip",
        headers={"Content-Disposition": f"attachment; filename=\"{filename}\""}
    )

@api_router.post("/admin/clients/{client_id}/upload", response_model=UploadResponse)
async def admin_upload_for_client(
    client_id: str,
    files: List[UploadFile] = File(...),
    admin: dict = Depends(get_admin_user)
):
    """Upload documents FOR a client (from preparer)"""
    global fs_bucket
    
    user = await db.users.find_one({"clientId": client_id}, {"_id": 0})
    if not user:
        raise HTTPException(status_code=404, detail="Client not found")
    
    if not files:
        raise HTTPException(status_code=400, detail="No files provided")
    
    for file in files:
        if not is_allowed_file(file.filename):
            raise HTTPException(status_code=400, detail=f"File type not allowed: {file.filename}")
    
    if fs_bucket is None:
        fs_bucket = AsyncIOMotorGridFSBucket(db)
    
    uploaded_files = []
    for file in files:
        content = await file.read()
        if len(content) > MAX_FILE_SIZE:
            raise HTTPException(status_code=400, detail=f"File {file.filename} exceeds 10MB limit")
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        stored_filename = f"{timestamp}_{file.filename}"
        
        metadata = {
            "clientId": client_id,
            "userId": user["id"],
            "originalFilename": file.filename,
            "mimeType": file.content_type or get_mime_type(file.filename),
            "uploadedAt": datetime.now(timezone.utc).isoformat(),
            "source": "preparer"  # Mark as from preparer
        }
        
        file_id = await fs_bucket.upload_from_stream(stored_filename, io.BytesIO(content), metadata=metadata)
        
        doc_record = {
            "id": str(file_id),
            "gridfsId": file_id,
            "clientId": client_id,
            "userId": user["id"],
            "filename": stored_filename,
            "originalFilename": file.filename,
            "mimeType": metadata["mimeType"],
            "size": len(content),
            "source": "preparer",
            "createdAt": datetime.now(timezone.utc).isoformat()
        }
        await db.documents.insert_one(doc_record)
        uploaded_files.append(file.filename)
        logger.info(f"Preparer uploaded file: {stored_filename} for client {client_id}")
    
    return UploadResponse(
        success=True,
        message=f"Successfully uploaded {len(uploaded_files)} document(s) for client",
        uploadedFiles=uploaded_files,
        fileCount=len(uploaded_files)
    )

# ==================== CLIENT DOCUMENT ROUTES ====================

@api_router.post("/documents/upload", response_model=UploadResponse)
async def upload_documents(files: List[UploadFile] = File(...), user: dict = Depends(get_current_user)):
    """Upload documents to secure storage"""
    global fs_bucket
    
    if not files:
        raise HTTPException(status_code=400, detail="No files provided")
    
    for file in files:
        if not is_allowed_file(file.filename):
            raise HTTPException(status_code=400, detail=f"File type not allowed: {file.filename}. Allowed: PDF, DOC, DOCX, JPG, PNG")
    
    if fs_bucket is None:
        fs_bucket = AsyncIOMotorGridFSBucket(db)
    
    uploaded_files = []
    client_id = user.get("clientId", user["id"][:8])
    
    for file in files:
        content = await file.read()
        if len(content) > MAX_FILE_SIZE:
            raise HTTPException(status_code=400, detail=f"File {file.filename} exceeds 10MB limit")
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        stored_filename = f"{timestamp}_{file.filename}"
        
        metadata = {
            "clientId": client_id,
            "userId": user["id"],
            "originalFilename": file.filename,
            "mimeType": file.content_type or get_mime_type(file.filename),
            "uploadedAt": datetime.now(timezone.utc).isoformat(),
            "source": "client"
        }
        
        file_id = await fs_bucket.upload_from_stream(stored_filename, io.BytesIO(content), metadata=metadata)
        
        doc_record = {
            "id": str(file_id),
            "gridfsId": file_id,
            "clientId": client_id,
            "userId": user["id"],
            "filename": stored_filename,
            "originalFilename": file.filename,
            "mimeType": metadata["mimeType"],
            "size": len(content),
            "source": "client",
            "createdAt": datetime.now(timezone.utc).isoformat()
        }
        await db.documents.insert_one(doc_record)
        uploaded_files.append(file.filename)
        logger.info(f"File uploaded: {stored_filename} for client {client_id}")
    
    # Send email notification
    client_name = f"{user['firstName']} {user['lastName']}"
    await send_email(ADMIN_EMAIL, f"Client Documents Uploaded – {client_name}",
                     get_document_upload_notification_html(client_name, client_id, len(uploaded_files), uploaded_files))
    
    return UploadResponse(success=True, message=f"Successfully uploaded {len(uploaded_files)} document(s)",
                         uploadedFiles=uploaded_files, fileCount=len(uploaded_files))

@api_router.get("/documents/uploads", response_model=List[DocumentResponse])
async def list_uploaded_documents(user: dict = Depends(get_current_user)):
    """List documents uploaded by the client"""
    client_id = user.get("clientId", user["id"][:8])
    docs = await db.documents.find({"clientId": client_id, "source": "client"}, {"_id": 0}).sort("createdAt", -1).to_list(100)
    
    return [DocumentResponse(id=doc["id"], name=doc["originalFilename"], mimeType=doc.get("mimeType", ""),
                            size=str(doc.get("size", "")), createdTime=doc.get("createdAt", ""), source="client") for doc in docs]

@api_router.get("/documents/downloads", response_model=List[DocumentResponse])
async def list_downloadable_documents(user: dict = Depends(get_current_user)):
    """List documents available for download (from preparer)"""
    client_id = user.get("clientId", user["id"][:8])
    docs = await db.documents.find({"clientId": client_id, "source": "preparer"}, {"_id": 0}).sort("createdAt", -1).to_list(100)
    
    return [DocumentResponse(id=doc["id"], name=doc["originalFilename"], mimeType=doc.get("mimeType", ""),
                            size=str(doc.get("size", "")), createdTime=doc.get("createdAt", ""), source="preparer") for doc in docs]

@api_router.get("/documents/download/{file_id}")
async def download_document(file_id: str, user: dict = Depends(get_current_user)):
    """Download a specific document"""
    global fs_bucket
    
    client_id = user.get("clientId", user["id"][:8])
    doc = await db.documents.find_one({"id": file_id, "clientId": client_id})
    
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    
    if fs_bucket is None:
        fs_bucket = AsyncIOMotorGridFSBucket(db)
    
    try:
        grid_out = await fs_bucket.open_download_stream(doc["gridfsId"])
        content = await grid_out.read()
        
        return StreamingResponse(
            io.BytesIO(content),
            media_type=doc.get("mimeType", "application/octet-stream"),
            headers={"Content-Disposition": f"attachment; filename=\"{doc['originalFilename']}\""}
        )
    except Exception as e:
        logger.error(f"Failed to download file: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to download document")

# ==================== CONTACT ROUTES ====================

@api_router.post("/contact", response_model=MessageResponse)
async def submit_contact(contact_data: ContactCreate):
    contact_doc = {
        "id": str(uuid.uuid4()),
        "fullName": contact_data.fullName,
        "phone": contact_data.phone,
        "email": contact_data.email,
        "service": contact_data.service,
        "message": contact_data.message,
        "createdAt": datetime.now(timezone.utc).isoformat()
    }
    
    await db.contacts.insert_one(contact_doc)
    await send_email(contact_data.email, "Thank You for Contacting Preciseo Tax Services", get_contact_confirmation_html(contact_data.fullName))
    await send_email(ADMIN_EMAIL, f"New Contact Inquiry: {contact_data.fullName} - {contact_data.service}", get_contact_admin_notification_html(contact_data.model_dump()))
    
    logger.info(f"Contact form submitted by: {contact_data.email}")
    return MessageResponse(success=True, message="Your inquiry has been submitted successfully.")

# ==================== STATUS ROUTES ====================

@api_router.get("/")
async def root():
    return {"message": "Preciseo Tax Services API", "status": "running"}

@api_router.get("/health")
async def health_check():
    return {"status": "healthy", "timestamp": datetime.now(timezone.utc).isoformat()}

# Include the router
app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()
