from __future__ import annotations

import os

from cryptography.fernet import Fernet, InvalidToken
from sqlmodel import Session, select


def vault_key() -> str:
    return (os.getenv("APP_VAULT_KEY") or "").strip()


def vault_key_valid() -> bool:
    key = vault_key()
    if not key:
        return False
    try:
        Fernet(key.encode("utf-8"))
    except (ValueError, TypeError):
        return False
    return True


def vault_status() -> dict:
    key = vault_key()
    valid = False
    if key:
        try:
            Fernet(key.encode("utf-8"))
            valid = True
        except (ValueError, TypeError):
            valid = False
    return {
        "encryption_enabled": bool(key) and valid,
        "key_source": "env APP_VAULT_KEY" if key else None,
        "plaintext_storage": False,
        "value_echo": False,
    }


def encrypt_secret(value: str) -> str:
    key = vault_key()
    if not key or not vault_key_valid():
        raise ValueError("vault_key_unavailable")
    return Fernet(key.encode("utf-8")).encrypt(value.encode("utf-8")).decode("ascii")


def decrypt_secret(ciphertext: str) -> str | None:
    key = vault_key()
    if not key or not vault_key_valid():
        return None
    try:
        plain = Fernet(key.encode("utf-8")).decrypt(ciphertext.encode("ascii"))
    except (InvalidToken, ValueError):
        return None
    return plain.decode("utf-8")


def vault_key_configured() -> bool:
    return vault_key_valid()
