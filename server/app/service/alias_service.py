"""模型类别 ↔ 知识行的别名映射（t_disease_alias）。

【为什么需要】
  识别结果的身份是 (model_key, class_id, class_name) 三元组，
  而不是全局唯一的 class_id —— 换模型后编号和名字都可能变，
  只有"这个模型的第 N 类对应库表哪一行"这件事是稳定的。
  这张表就是把这件事记下来：确认一次，永久生效。

【model_key】
  权重文件的 sha256 前 12 位。用内容而不是文件名，避免"文件名没变、内容被换"。
  结果按 (路径, 大小, 修改时间) 缓存，避免每次识别都读 20MB 文件算哈希。
"""
import hashlib
from difflib import SequenceMatcher
from pathlib import Path

from sqlalchemy.orm import Session

from app.db.session import Base
from app.models.alias import DiseaseAlias
from app.models.disease import Disease


# ---------------- 模型指纹 ----------------

_key_cache: dict[str, str] = {}


def fingerprint(path: str | Path) -> str:
    """权重文件内容哈希前 12 位。按 (路径, 大小, mtime) 缓存。"""
    p = Path(path)
    if not p.exists():
        return ""
    st = p.stat()
    sig = f"{p}|{st.st_size}|{int(st.st_mtime)}"
    if sig in _key_cache:
        return _key_cache[sig]
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    key = h.hexdigest()[:12]
    _key_cache.clear()
    _key_cache[sig] = key
    return key


def active_key() -> str:
    """当前生效模型的指纹。"""
    from app.service import model_service

    data = model_service._read()  # noqa: SLF001 — 同包内部工具
    active_id = data.get("active")
    entry = next((m for m in data["models"] if m["id"] == active_id), None)
    path = entry["path"] if entry else None
    if not path:
        from app.core.config import settings

        path = str(settings.model_abs_path)
    return fingerprint(path)


# ---------------- 查询 / 保存 ----------------


def lookup(db: Session, model_key: str, class_id: int):
    """别名表精确命中，返回 disease_id（可能为 None 表示"明确未映射"）。

    返回 (命中?, disease_id)
    """
    row = (
        db.query(DiseaseAlias)
        .filter(DiseaseAlias.model_key == model_key, DiseaseAlias.model_class_id == class_id)
        .first()
    )
    if row is None:
        return False, None
    return True, row.disease_id


def _similarity(a: str, b: str) -> float:
    from app.service.disease_map import normalize  # 惰性导入，避免循环依赖

    na, nb = normalize(a), normalize(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    if na in nb or nb in na:
        return 0.9
    return SequenceMatcher(None, na, nb).ratio()


def suggest(db: Session, class_name: str, top: int = 3) -> list[dict]:
    """给一个模型类名，返回最像的几条库表行（名称相似度）。"""
    rows = db.query(Disease).all()
    scored = []
    for r in rows:
        s = _similarity(class_name, r.class_name)
        if s >= 0.45:
            scored.append((s, r))
    scored.sort(key=lambda x: -x[0])
    return [
        {
            "disease_id": r.id,
            "class_id": r.class_id,
            "class_name": r.class_name,
            "disease_name": r.disease_name,
            "crop_name": r.crop_name,
            "score": round(s, 3),
        }
        for s, r in scored[:top]
    ]


def status(db: Session) -> dict:
    """模型页用：列出每个类别的映射状态 + 自动候选。"""
    from app.service.yolo_service import class_names

    key = active_key()
    classes = class_names()
    rows = db.query(Disease).all()
    by_id = {r.id: r for r in rows}

    aliases = {
        a.model_class_id: a
        for a in db.query(DiseaseAlias).filter(DiseaseAlias.model_key == key).all()
    }

    items = []
    mapped = 0
    for c in classes:
        cid, cname = c["class_id"], c["class_name"]
        a = aliases.get(cid)
        row = by_id.get(a.disease_id) if a and a.disease_id else None
        if a is not None and a.disease_id:
            mapped += 1
        items.append({
            "class_id": cid,
            "model_name": cname,
            "mapped": bool(a and a.disease_id),
            "confirmed": bool(a.confirmed) if a else False,
            "disease_id": a.disease_id if a else None,
            "disease_class_id": row.class_id if row else None,
            "disease_name": row.class_name if row else None,
            "suggest": suggest(db, cname),
        })

    return {
        "model_key": key,
        "total": len(classes),
        "mapped": mapped,
        "items": items,
        "candidates": [
            {"id": r.id, "class_id": r.class_id, "class_name": r.class_name, "crop_name": r.crop_name}
            for r in rows
        ],
    }


def save(db: Session, model_key: str, items: list[dict]) -> dict:
    """批量写入映射。items: [{class_id, model_name, disease_id}]"""
    saved = 0
    for it in items:
        cid = it.get("class_id")
        if cid is None:
            continue
        row = (
            db.query(DiseaseAlias)
            .filter(DiseaseAlias.model_key == model_key, DiseaseAlias.model_class_id == cid)
            .first()
        )
        if row is None:
            row = DiseaseAlias(model_key=model_key, model_class_id=cid)
            db.add(row)
        row.model_name = it.get("model_name") or row.model_name
        row.disease_id = it.get("disease_id")
        row.confirmed = 1 if it.get("disease_id") else 0
        saved += 1
    db.commit()
    return {"saved": saved, "model_key": model_key}


def orphans(db: Session) -> list[dict]:
    """别名指向的库表行已经不存在了 —— 页面要提示。"""
    rows = db.query(DiseaseAlias).all()
    ids = {r.id for r in db.query(Disease).all()}
    return [
        {"model_key": a.model_key, "class_id": a.model_class_id, "disease_id": a.disease_id}
        for a in rows if a.disease_id and a.disease_id not in ids
    ]


def autoseed(db: Session, threshold: float = 0.9) -> dict:
    """给"还没映射"的类别自动预填高置信候选（confirmed=0，表示自动）。

    什么时候调用：
      - 切换到新模型后（新模型没有任何映射记录）
      - 手动触发"一键采纳"
    只填高置信的（默认相似度≥0.9），剩下的一半留给人看，避免自动填错。
    """
    from app.service.yolo_service import class_names

    key = active_key()
    if not key:
        return {"model_key": "", "seeded": 0}

    existing = {
        a.model_class_id
        for a in db.query(DiseaseAlias).filter(DiseaseAlias.model_key == key).all()
        if a.disease_id
    }

    seeded = 0
    for c in class_names():
        cid, cname = c["class_id"], c["class_name"]
        if cid in existing:
            continue
        top = suggest(db, cname, top=1)
        if not top or top[0]["score"] < threshold:
            continue
        row = (
            db.query(DiseaseAlias)
            .filter(DiseaseAlias.model_key == key, DiseaseAlias.model_class_id == cid)
            .first()
        )
        if row is None:
            row = DiseaseAlias(model_key=key, model_class_id=cid)
            db.add(row)
        row.model_name = cname
        row.disease_id = top[0]["disease_id"]
        row.confirmed = 0
        seeded += 1

    if seeded:
        db.commit()
    return {"model_key": key, "seeded": seeded, "threshold": threshold}