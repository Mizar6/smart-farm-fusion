"""模型管理接口：上传 / 列表 / 切换 / 删除。"""
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.service import alias_service, disease_sync, model_service
from app.utils.response import success

router = APIRouter(prefix="/api/model", tags=["模型管理"])

MAX_SIZE = 300 * 1024 * 1024


@router.get("/list")
def list_all():
    return success(model_service.list_models())


@router.post("/upload")
async def upload(file: UploadFile = File(...), name: str = Form("")):
    content = await file.read()
    if len(content) > MAX_SIZE:
        raise HTTPException(status_code=400, detail="文件超过 300MB")
    try:
        entry = model_service.add_model(file.filename or "model.pt", content, name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return success(entry)


@router.post("/{model_id}/activate")
def activate(model_id: str, db: Session = Depends(get_db)):
    try:
        entry = model_service.activate(model_id)
    except PermissionError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    # 新模型没有映射记录时，自动预填高置信候选（confirmed=0，标记为自动）
    try:
        seed = alias_service.autoseed(db)
    except Exception:
        seed = {"seeded": 0}

    return success({
        "activated": entry["id"],
        "name": entry["name"],
        "class_num": entry["class_num"],
        "auto_mapped": seed.get("seeded", 0),
    })


@router.delete("/{model_id}")
def remove(model_id: str):
    try:
        model_service.remove_model(model_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return success({"removed": model_id})
@router.get("/disease-check")
def disease_check_api(db: Session = Depends(get_db)):
    """当前模型类别与 t_disease 表的差异（只读）。"""
    return success(disease_sync.check(db))


@router.post("/disease-sync")
def disease_sync_api(db: Session = Depends(get_db)):
    """把当前模型缺失的类别补进 t_disease（只补不删）。"""
    return success(disease_sync.sync(db), "同步完成")
@router.get("/alias")
def alias_status(db: Session = Depends(get_db)):
    """当前模型的类别映射状态（含自动候选）。"""
    return success(alias_service.status(db))


@router.post("/alias/save")
def alias_save(payload: dict, db: Session = Depends(get_db)):
    """保存映射：{"items": [{"class_id": 3, "model_name": "...", "disease_id": 12}]}"""
    items = payload.get("items") or []
    key = payload.get("model_key") or alias_service.active_key()
    if not key:
        raise HTTPException(status_code=400, detail="拿不到模型指纹")
    return success(alias_service.save(db, key, items), "映射已保存")

@router.post("/{model_id}/threshold")
def set_threshold_api(model_id: str, payload: dict):
    """调整该模型的 mAP50 上线阈值，返回重算后的结果。"""
    try:
        threshold = float(payload.get("threshold"))
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="threshold 必须是数字")
    if not (0 < threshold <= 1):
        raise HTTPException(status_code=400, detail="threshold 必须在 0 与 1 之间")
    try:
        entry = model_service.set_threshold(model_id, threshold)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return success({"id": model_id, "threshold": entry.get("threshold"), "passed": entry.get("passed")})