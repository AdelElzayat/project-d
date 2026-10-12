from cryptography.fernet import Fernet, InvalidToken

from app.config import get_settings


def _get_fernet() -> Fernet:
    settings = get_settings()
    if not settings.credential_key:
        raise RuntimeError("CREDENTIAL_KEY is not configured")
    try:
        return Fernet(settings.credential_key.encode())
    except (ValueError, TypeError) as exc:
        raise RuntimeError("CREDENTIAL_KEY is not a valid Fernet key") from exc


def encrypt_credential(plaintext: str) -> str:
    return _get_fernet().encrypt(plaintext.encode()).decode()


def decrypt_credential(token: str) -> str:
    try:
        return _get_fernet().decrypt(token.encode()).decode()
    except InvalidToken as exc:
        raise ValueError("Unable to decrypt credential") from exc
