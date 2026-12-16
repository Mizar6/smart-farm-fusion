"""病虫害图鉴接口：列表检索 + 单条详情（含图谱邻居）。"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.disease import Disease
from app.service import kg as kg_service
from app.utils.response import success

router = APIRouter(prefix="/api/library", tags=["病虫害图鉴"])


def _category(d: Disease) -> str:
    if d.is_healthy:
        return "健康"
    name = (d.disease_name or d.class_name or "")
    return "虫害" if any(k in name for k in ("虫", "螨", "蚜", "螟")) else "病害"


def _brief(text: str | None, n: int = 46) -> str:
    text = (text or "").strip().replace("\n", " ")
    return text[:n] + "…" if len(text) > n else text


@router.get("/list")
def list_items(q: str = "", crop: str = "", db: Session = Depends(get_db)):
    query = db.query(Disease)
    if q:
        like = f"%{q}%"
        query = query.filter(
            or_(
                Disease.disease_name.like(like),
                Disease.class_name.like(like),
                Disease.crop_name.like(like),
                Disease.symptom.like(like),
            )
        )
    if crop:
        query = query.filter(Disease.crop_name == crop)

    rows = query.order_by(Disease.class_id).all()
    crops = sorted({r.crop_name for r in db.query(Disease).all() if r.crop_name})
    items = [
        {
            "id": r.class_id,
            "name": r.disease_name or r.class_name,
            "class_name": r.class_name,
            "crop": r.crop_name or "未标注",
            "level": r.level or "中",
            "category": _category(r),
            "brief": _brief(r.symptom or r.harm),
        }
        for r in rows
    ]
    return success({"total": len(items), "items": items, "crops": crops})


@router.get("/{class_id}")
def detail(class_id: int, db: Session = Depends(get_db)):
    row = db.query(Disease).filter(Disease.class_id == class_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="未找到该条目")

    neighbors = kg_service.expand(db, row.disease_name or row.class_name, limit=12)
    return success(
        {
            "id": row.class_id,
            "name": row.disease_name or row.class_name,
            "class_name": row.class_name,
            "crop": row.crop_name or "未标注",
            "level": row.level or "中",
            "category": _category(row),
            "overview": row.harm or "",
            "symptom": row.symptom or "",
            "control": row.control_plan or "",
            "regulation": "",
            "neighbors": neighbors,
        }
    )
