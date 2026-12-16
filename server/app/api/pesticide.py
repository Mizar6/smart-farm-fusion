"""药剂资料接口：从防治方案里汇总药剂，反查适用病害与原始用药说明。"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.disease import Disease
from app.service.kg import split_drugs
from app.utils.response import success

router = APIRouter(prefix="/api/pesticide", tags=["药剂资料"])


def _index(db: Session) -> dict[str, dict]:
    """构建 药剂名 → {病害列表, 原始说明} 的索引。"""
    index: dict[str, dict] = {}
    for d in db.query(Disease).order_by(Disease.class_id).all():
        name = d.disease_name or d.class_name
        for drug in split_drugs(d.control_plan):
            item = index.setdefault(drug, {"name": drug, "diseases": [], "raw": []})
            item["diseases"].append(
                {
                    "id": d.class_id,
                    "crop": d.crop_name or "未标注",
                    "disease": name,
                }
            )
            plan = (d.control_plan or "").strip()
            if plan and plan not in item["raw"]:
                item["raw"].append(plan)
    return index


@router.get("/list")
def list_all(q: str = "", db: Session = Depends(get_db)):
    index = _index(db)
    items = []
    for name, item in index.items():
        if q and q not in name:
            continue
        crops = sorted({d["crop"] for d in item["diseases"]})
        items.append(
            {
                "name": name,
                "disease_count": len(item["diseases"]),
                "crops": crops,
                "brief": "、".join(d["disease"] for d in item["diseases"][:3]),
            }
        )
    items.sort(key=lambda x: (-x["disease_count"], x["name"]))
    return success({"total": len(items), "items": items})


@router.get("/{name}")
def detail(name: str, db: Session = Depends(get_db)):
    index = _index(db)
    item = index.get(name)
    if not item:
        raise HTTPException(status_code=404, detail="未找到该药剂")
    return success(
        {
            "name": item["name"],
            "diseases": item["diseases"],
            "raw": item["raw"],
        }
    )
