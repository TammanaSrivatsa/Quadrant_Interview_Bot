"""Authentication helpers for password hashing."""

import hashlib
import logging
import os
import warnings

import bcrypt

# Passlib 1.7.4 compatibility fix with bcrypt >= 4.1.0 / 5.0.0:
# 1. bcrypt 4.1.0+ removed the __about__ module that passlib 1.7.4 expects for version detection
if not hasattr(bcrypt, "__about__"):
    class _BcryptAbout:
        __version__ = getattr(bcrypt, "__version__", "4.0.1")
    bcrypt.__about__ = _BcryptAbout()

# 2. Modern bcrypt raises ValueError if password > 72 bytes. Passlib's detect_wrap_bug
# probes with a 255-byte secret, crashing backend initialization.
# Slicing password to 72 bytes restores backward compatibility and prevents crashes.
if not getattr(bcrypt, "_passlib_patched", False):
    _orig_hashpw = bcrypt.hashpw
    def _safe_hashpw(password, salt):
        if isinstance(password, (bytes, bytearray)) and len(password) > 72:
            password = password[:72]
        return _orig_hashpw(password, salt)
    bcrypt.hashpw = _safe_hashpw

    _orig_checkpw = bcrypt.checkpw
    def _safe_checkpw(password, hashed_password):
        if isinstance(password, (bytes, bytearray)) and len(password) > 72:
            password = password[:72]
        return _orig_checkpw(password, hashed_password)
    bcrypt.checkpw = _safe_checkpw
    bcrypt._passlib_patched = True

from dotenv import load_dotenv
from passlib.context import CryptContext
from passlib.exc import PasswordValueError, UnknownHashError

logger = logging.getLogger(__name__)

# ---------------------------
# Auth Config
# ---------------------------
from core.config import config

SECRET_KEY = config.SECRET_KEY

# Use bcrypt_sha256 to avoid bcrypt's 72-byte password limit while keeping
# compatibility with older bcrypt hashes and other standard algorithms.
pwd_context = CryptContext(
    schemes=["bcrypt_sha256", "bcrypt", "pbkdf2_sha256", "sha256_crypt"],
    deprecated="auto"
)

# ---------------------------
# Password Helpers
# ---------------------------
def hash_password(password: str) -> str:
    """Hash a plain-text password before storing in DB."""
    try:
        return pwd_context.hash(password)
    except Exception as exc:
        logger.warning(f"Passlib hash failed ({exc}), falling back to direct native bcrypt")
        pwd_bytes = password.encode("utf-8")[:72]
        salt = bcrypt.gensalt()
        return bcrypt.hashpw(pwd_bytes, salt).decode("utf-8")

def verify_password(plain_password: str, stored_password: str | None) -> bool:
    """Validate login password against stored hash.

    Handles:
    - Native bcrypt ($2a$, $2b$, $2y$) directly via bcrypt.checkpw
    - Passlib hashes (bcrypt_sha256, legacy bcrypt, pbkdf2, sha256_crypt)
    - Raw SHA-256 / MD5 hex digests
    - Legacy plain-text fallback
    """
    if not stored_password or not plain_password:
        return False

    raw_stored = stored_password.strip()
    raw_plain = plain_password

    # Test both exact plain password and trimmed plain password
    plain_candidates = [raw_plain]
    if raw_plain.strip() != raw_plain:
        plain_candidates.append(raw_plain.strip())

    for candidate_pw in plain_candidates:
        pw_bytes = candidate_pw.encode("utf-8")

        # 1. Direct native bcrypt check for standard $2a$, $2b$, $2y$ hashes
        if raw_stored.startswith(("$2a$", "$2b$", "$2y$")):
            try:
                if bcrypt.checkpw(pw_bytes, raw_stored.encode("utf-8")):
                    return True
            except Exception as exc:
                logger.debug(f"Direct bcrypt verification failed: {exc}")

        # 2. Passlib context verification (handles bcrypt_sha256, bcrypt, pbkdf2, etc.)
        try:
            if pwd_context.verify(candidate_pw, raw_stored):
                return True
        except (UnknownHashError, PasswordValueError, TypeError, ValueError) as exc:
            logger.debug(f"Passlib verification exception: {exc}")
        except Exception as exc:
            logger.debug(f"Unexpected passlib error: {exc}")

        # 3. Direct bcrypt fallback (in case prefix check missed)
        try:
            if bcrypt.checkpw(pw_bytes, raw_stored.encode("utf-8")):
                return True
        except Exception:
            pass

        # 4. Raw SHA-256 hex digest check
        if hashlib.sha256(pw_bytes).hexdigest().lower() == raw_stored.lower():
            return True

        # 5. Raw MD5 hex digest check
        if hashlib.md5(pw_bytes).hexdigest().lower() == raw_stored.lower():
            return True

        # 6. Legacy fallback: plain-text equality match
        if candidate_pw == raw_stored or candidate_pw == stored_password:
            return True

    return False


def password_needs_upgrade(stored_password: str | None) -> bool:
    """Return True when password should be re-hashed with current policy."""
    if not stored_password:
        return True
    # If stored as plain-text or standard bcrypt, upgrade to bcrypt_sha256
    if not stored_password.startswith("$bcrypt-sha256$"):
        return True
    try:
        scheme = pwd_context.identify(stored_password)
        if not scheme:
            return True
        return bool(pwd_context.needs_update(stored_password))
    except (UnknownHashError, PasswordValueError, TypeError, ValueError):
        return True
