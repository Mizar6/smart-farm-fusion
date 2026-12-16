"""模型类别 ↔ t_disease 表的同步。

【要解决的问题】
  t_disease 是照着某一版模型的 30 个类别建的表。换一个类别不同的模型后：
    - 新模型的类别在表里没有对应行 → 识别后显示"未知"
    - 表里老模型的行没有模型再用 → 变成脏数据
  这个模块负责把"当前生效模型"的类别同步进表里，让两边始终对得上。

【策略】
  - 只补不删：缺的类别插入占位行；表里多出来的行保留（不删数据，只报告）
  - 占位行会尽力从类名里拆出「作物 / 病名 / 是否健康」
  - symptom / control_plan 留空，等人工补充，页面上会提示"待补充"
"""
from sqlalchemy.orm import Session

from app.models.disease import Disease
from app.service.disease_map import normalize
from app.service.yolo_service import class_names

# 常见作物名，用来从"苹果黑星病叶片"里切出「苹果」和「黑星病」
_CROPS = [
    "苹果", "甜椒", "蓝莓", "樱桃", "玉米", "桃子", "桃", "马铃薯", "土豆",
    "树莓", "大豆", "南瓜", "草莓", "番茄", "西红柿", "葡萄", "黄瓜", "辣椒",
    "水稻", "小麦", "柑橘", "梨", "香蕉", "西瓜", "白菜",
]

_SUFFIXES = ("叶片", "叶子", "叶")


def _split_name(class_name: str) -> dict:
    """把「苹果黑星病叶片」拆成 crop=苹果 / disease=黑星病 / healthy=False。"""
    name = (class_name or "").strip()
    crop = ""
    for c in sorted(_CROPS, key=len, reverse=True):
        if name.startswith(c):
            crop = c
            break

    disease = name[len(crop):] if crop else name
    for suf in _SUFFIXES:
        if disease.endswith(suf):
            disease = disease[: -len(suf)]
            break

    healthy = "健康" in name or not disease
    if healthy and not disease:
        disease = "健康"
    return {"crop": crop, "disease": disease or "未分类", "healthy": healthy}


def check(db: Session) -> dict:
    """对比当前模型类别与 t_disease，返回差异清单（只读，不写库）。"""
    classes = class_names()
    rows = db.query(Disease).all()
    by_id = {r.class_id: r for r in rows}
    db_names = {normalize(r.class_name) for r in rows}

    missing, differs = [], []
    for c in classes:
        cid, cname = c["class_id"], c["class_name"]
        row = by_id.get(cid)
        if row is None:
            if normalize(cname) not in db_names:
                missing.append({"class_id": cid, "class_name": cname})
        elif normalize(row.class_name) != normalize(cname):
            differs.append({
                "class_id": cid, "model_name": cname, "db_name": row.class_name,
            })

    model_ids = {c["class_id"] for c in classes}
    orphan = [
        {"class_id": r.class_id, "class_name": r.class_name}
        for r in rows if r.class_id not in model_ids
    ]

    return {
        "total": len(classes),
        "db_rows": len(rows),
        "missing": missing,
        "differs": differs,
        "orphan": orphan,
        "in_sync": not missing and not differs and not orphan,
    }


def sync(db: Session) -> dict:
    """把当前模型缺失的类别插入 t_disease，返回新增明细。"""
    report = check(db)
    created = []

    for item in report["missing"]:
        parts = _split_name(item["class_name"])
        row = Disease(
            class_id=item["class_id"],
            class_name=item["class_name"],
            crop_name=parts["crop"] or "未分类",
            disease_name=parts["disease"],
            is_healthy=1 if parts["healthy"] else 0,
            symptom="（待补充）该类别由模型同步生成，尚未录入症状描述。",
            harm="",
            control_plan="",
            level="",
            image_path=None,
        )
        db.add(row)
        created.append({
            "class_id": item["class_id"],
            "class_name": item["class_name"],
            "crop_name": row.crop_name,
            "disease_name": row.disease_name,
            "is_healthy": row.is_healthy,
        })

    if created:
        db.commit()

    return {
        "created": created,
        "created_count": len(created),
        "differs": report["differs"],
        "orphan": report["orphan"],
        "db_rows": report["db_rows"] + len(created),
    }
