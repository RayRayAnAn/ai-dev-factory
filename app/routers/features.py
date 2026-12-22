from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from app.db import get_session
from app.models import FEATURE_STATUSES, Feature, FeatureCreate, FeatureStatusUpdate, Project

router = APIRouter(prefix="/api/features", tags=["features"])


@router.get("")
def list_features(project_id: int | None = None, session: Session = Depends(get_session)):
    statement = select(Feature).order_by(Feature.id)
    if project_id is not None:
        statement = statement.where(Feature.project_id == project_id)
    return session.exec(statement).all()


@router.post("", status_code=201)
def create_feature(payload: FeatureCreate, session: Session = Depends(get_session)):
    project = session.get(Project, payload.project_id)
    if project is None or project.deleted:
        raise HTTPException(status_code=404, detail="项目不存在")
    feature = Feature(
        project_id=payload.project_id,
        title=payload.title.strip(),
        module=(payload.module or None),
        priority=payload.priority,
    )
    session.add(feature)
    session.commit()
    session.refresh(feature)
    return feature


@router.patch("/{feature_id}/status")
def update_feature_status(feature_id: int, payload: FeatureStatusUpdate, session: Session = Depends(get_session)):
    if payload.status not in FEATURE_STATUSES:
        raise HTTPException(status_code=400, detail="状态必须是 待审查/待派发/开发中")
    feature = session.get(Feature, feature_id)
    if feature is None:
        raise HTTPException(status_code=404, detail="Feature不存在")
    feature.status = payload.status
    from app.db import utcnow

    feature.updated_at = utcnow()
    session.add(feature)
    session.commit()
    session.refresh(feature)
    return feature
