from __future__ import annotations

import os
import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from app.audit import record_audit
from app.db import get_session
from app.models import VaultSecret, VaultSecretStore
from app.vault import decrypt_secret, encrypt_secret, vault_status

router = APIRouter(prefix="/api/vault", tags=["vault"])


def serialize_secret(item: VaultSecret) -> dict:
    return {
        "id": item.id,
        "name": item.name,
        "key_source": "env APP_VAULT_KEY",
        "plaintext_storage": False,
        "ciphertext_length": len(item.ciphertext),
        "created_at": item.created_at.isoformat(),
    }


@router.get("/config")
def vault_config():
    return {"status": "ok", **vault_status()}


@router.post("/secrets", status_code=201)
def store_secret(payload: VaultSecretStore, session: Session = Depends(get_session)):
    name = payload.name.strip()
    value = payload.value
    if not name:
        raise HTTPException(status_code=422, detail="name_required")
    if not value:
        raise HTTPException(status_code=422, detail="value_required")
    existing = session.exec(select(VaultSecret).where(VaultSecret.name == name)).first()
    if existing is not None:
        raise HTTPException(status_code=409, detail="secret_name_duplicate")
    try:
        ciphertext = encrypt_secret(value)
    except ValueError:
        raise HTTPException(status_code=409, detail="vault_key_unavailable")
    secret = VaultSecret(name=name, ciphertext=ciphertext)
    session.add(secret)
    session.commit()
    session.refresh(secret)
    record_audit(
        "vault_secret_store",
        actor="anonymous",
        role=None,
        target_type="secret",
        target_id=secret.id,
        detail={"name": name, "plaintext_storage": False},
    )
    return serialize_secret(secret)


@router.get("/secrets")
def list_secrets(session: Session = Depends(get_session)):
    items = session.exec(select(VaultSecret).order_by(VaultSecret.id)).all()
    return {"status": "ok", "count": len(items),
            "value_echo": False, "items": [serialize_secret(item) for item in items]}


@router.post("/secrets/{secret_id}/verify")
def verify_secret(secret_id: int, payload: VaultSecretStore, session: Session = Depends(get_session)):
    secret = session.get(VaultSecret, secret_id)
    if secret is None:
        raise HTTPException(status_code=404, detail="secret不存在")
    plain = decrypt_secret(secret.ciphertext)
    matches = bool(plain is not None and plain == payload.value)
    record_audit(
        "vault_secret_verify",
        actor="anonymous",
        role=None,
        target_type="secret",
        target_id=secret.id,
        detail={"matches": matches},
    )
    return {"status": "ok", "secret_id": secret.id, "matches": matches}
