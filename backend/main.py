
from pathlib import Path

from fastapi import FastAPI, Depends, HTTPException, Response
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from backend.routes.chat import router as chat_router
from backend.routes.documents import router as documents_router
from backend.routes.search import router as search_router

from backend.auth import get_current_user
from backend.database import test_database_connection, get_db
from backend.models import UserProfile


app = FastAPI(
    title="DocuMind AI",
    description="AI-Powered Smart Document Management System",
    version="1.0.0"
)

# Register API routers once.
app.include_router(documents_router)
app.include_router(search_router)
app.include_router(chat_router)

# Project directories.
BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"

# Serve CSS and JavaScript.
app.mount(
    "/css",
    StaticFiles(directory=FRONTEND_DIR / "css"),
    name="css"
)

app.mount(
    "/js",
    StaticFiles(directory=FRONTEND_DIR / "js"),
    name="js"
)

# Frontend pages.
@app.get("/")
def home():
    return FileResponse(FRONTEND_DIR / "index.html")


@app.get("/login.html")
@app.get("/login")
def login():
    return FileResponse(FRONTEND_DIR / "login.html")


@app.get("/dashboard.html")
@app.get("/dashboard")
def dashboard():
    return FileResponse(FRONTEND_DIR / "dashboard.html")


@app.get("/register.html")
@app.get("/register")
def register():
    return FileResponse(FRONTEND_DIR / "register.html")


# Health check.
@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return Response(status_code=204)


@app.get("/health")
def health():
    return {"status": "healthy"}


# Database health check.
@app.get("/db-health")
def database_health():
    try:
        result = test_database_connection()
        return {
            "status": "connected",
            "database": "Neon PostgreSQL",
            "test_result": result
        }
    except Exception:
        raise HTTPException(
            status_code=503,
            detail="Database connection failed. Check backend configuration."
        )


# Authenticated user information.
@app.get("/api/me")
def get_my_profile(
    current_user: dict = Depends(get_current_user)
):
    return {
        "message": "Authentication successful",
        "user": current_user
    }


# User profile.
@app.get("/api/profile")
def get_profile(
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    user_id = current_user["user_id"]

    try:
        profile = db.query(UserProfile).filter(
            UserProfile.auth_user_id == user_id
        ).first()

        if not profile:
            profile = UserProfile(auth_user_id=user_id)
            db.add(profile)
            db.commit()
            db.refresh(profile)
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=503,
            detail="Unable to access user profile right now."
        )

    return {
        "message": "User profile retrieved successfully",
        "profile": {
            "user_id": profile.auth_user_id,
            "display_name": profile.display_name,
            "email": current_user.get("email"),
            "created_at": (
                profile.created_at.isoformat()
                if profile.created_at else None
            )
        }
    }
