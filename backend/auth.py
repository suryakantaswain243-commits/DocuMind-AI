
import os
import threading
from pathlib import Path

import jwt
from jwt import PyJWKClient
from fastapi import HTTPException, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

AUTH_BASE_URL = (os.getenv("NEON_AUTH_BASE_URL") or "").strip()
JWKS_URL = (os.getenv("NEON_AUTH_JWKS_URL") or "").strip()

# Neon Managed Auth issuer is the URL origin.
ISSUER = AUTH_BASE_URL.split("/neondb/")[0].rstrip("/") if AUTH_BASE_URL else ""

_jwks_client = None
_jwks_lock = threading.Lock()

security = HTTPBearer(auto_error=False)


def _get_jwks_client() -> PyJWKClient:
    global _jwks_client

    if not AUTH_BASE_URL or not JWKS_URL:
        raise HTTPException(
            status_code=503,
            detail="Authentication service is not configured."
        )

    if _jwks_client is None:
        with _jwks_lock:
            if _jwks_client is None:
                _jwks_client = PyJWKClient(
                    JWKS_URL,
                    cache_keys=True,
                    lifespan=600,
                    timeout=10,
                )

    return _jwks_client


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security)
):
    if credentials is None:
        raise HTTPException(
            status_code=401,
            detail="Authentication required"
        )

    client = _get_jwks_client()

    try:
        token = credentials.credentials

        signing_key = client.get_signing_key_from_jwt(token)

        payload = jwt.decode(
            token,
            signing_key.key,
            algorithms=["EdDSA"],
            issuer=ISSUER,
            options={
                "require": ["exp", "sub", "iss"],
                "verify_aud": False
            }
        )

        return {
            "user_id": str(payload["sub"]),
            "email": payload.get("email")
        }

    except jwt.PyJWTError:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired authentication token"
        )
    except Exception:
        raise HTTPException(
            status_code=401,
            detail="Authentication verification failed"
        )
