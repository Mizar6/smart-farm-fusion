"""智慧农场 8 张课程设计报告表的只读接口。"""
from fastapi import APIRouter, Query
from sqlalchemy import text
import requests

from app.core.config import settings
from app.db.session import engine
from app.utils.response import fail, success

router = APIRouter(prefix="/api/farm", tags=["智慧农场"])

TABLES = {
    "farm", "crop", "plot", "sensor", "environment_data",
    "farming_operation", "alarm", "daily_stat",
}


@router.get("/table/{table}")
def table_rows(table: str, page: int = Query(1, ge=1), page_size: int = Query(10, ge=1, le=100)):
    if table not in TABLES:
        return fail("不支持的智慧农场表")
    offset = (page - 1) * page_size
    with engine.connect() as conn:
        rows = conn.execute(
            text(f"SELECT * FROM `{table}` ORDER BY 1 LIMIT :limit OFFSET :offset"),
            {"limit": page_size, "offset": offset},
        ).mappings().all()
        total = conn.execute(text(f"SELECT COUNT(*) FROM `{table}`")).scalar() or 0
    return success({"records": [dict(r) for r in rows], "total": total, "pageNum": page, "pageSize": page_size})


@router.get("/environment")
def environment():
    with engine.connect() as conn:
        env_by_type = conn.execute(text(
            "SELECT s.sensor_type, ROUND(AVG(e.value),2) AS avg_value, COUNT(*) AS cnt "
            "FROM environment_data e JOIN sensor s ON s.sensor_id=e.sensor_id "
            "GROUP BY s.sensor_type ORDER BY s.sensor_type"
        )).mappings().all()
        latest_env = conn.execute(text(
            "SELECT e.data_id, e.plot_id, s.sensor_type, e.value, e.unit, e.record_time "
            "FROM environment_data e JOIN sensor s ON s.sensor_id=e.sensor_id "
            "ORDER BY e.record_time DESC LIMIT 12"
        )).mappings().all()
        alarm_by_type = conn.execute(text(
            "SELECT alarm_type, COUNT(*) AS cnt FROM alarm GROUP BY alarm_type ORDER BY cnt DESC"
        )).mappings().all()
        latest_alarms = conn.execute(text(
            "SELECT alarm_id, plot_id, alarm_type, alarm_desc, alarm_time, handled "
            "FROM alarm ORDER BY alarm_time DESC LIMIT 8"
        )).mappings().all()
        trend = conn.execute(text(
            "SELECT stat_date, avg_temp, avg_hum, avg_light, env_count "
            "FROM daily_stat WHERE plot_id=1 ORDER BY stat_date DESC LIMIT 7"
        )).mappings().all()
    return success({
        "envByType": [dict(r) for r in env_by_type],
        "latestEnv": [dict(r) for r in latest_env],
        "alarmByType": [dict(r) for r in alarm_by_type],
        "latestAlarms": [dict(r) for r in latest_alarms],
        "dailyTrend": [dict(r) for r in reversed(trend)],
    })


@router.get("/overview")
def overview():
    with engine.connect() as conn:
        counts = {}
        for t in TABLES:
            counts[t] = conn.execute(text(f"SELECT COUNT(*) FROM `{t}`")).scalar() or 0
    return success({"counts": counts})


@router.get("/alarms")
def alarms(status: str = Query("all"), page: int = Query(1, ge=1), page_size: int = Query(10, ge=1, le=100)):
    where = ""
    if status == "unhandled":
        where = "WHERE a.handled = 0"
    elif status == "handled":
        where = "WHERE a.handled = 1"
    offset = (page - 1) * page_size
    with engine.connect() as conn:
        rows = conn.execute(text(
            "SELECT a.alarm_id, a.plot_id, p.plot_name, a.data_id, a.alarm_type, "
            "a.alarm_desc, a.alarm_time, a.handled "
            "FROM alarm a LEFT JOIN plot p ON p.plot_id = a.plot_id "
            f"{where} ORDER BY a.alarm_time DESC LIMIT :limit OFFSET :offset"
        ), {"limit": page_size, "offset": offset}).mappings().all()
        total = conn.execute(text(
            f"SELECT COUNT(*) FROM alarm a {where.replace('a.handled', 'a.handled')}"
        )).scalar() or 0
        counts = {
            "all": conn.execute(text("SELECT COUNT(*) FROM alarm")).scalar() or 0,
            "unhandled": conn.execute(text("SELECT COUNT(*) FROM alarm WHERE handled = 0")).scalar() or 0,
            "handled": conn.execute(text("SELECT COUNT(*) FROM alarm WHERE handled = 1")).scalar() or 0,
        }
    return success({"records": [dict(r) for r in rows], "total": total, "pageNum": page, "pageSize": page_size, "counts": counts})


@router.post("/alarms/{alarm_id}/handled")
def mark_handled(alarm_id: int):
    with engine.begin() as conn:
        result = conn.execute(text("UPDATE alarm SET handled = 1 WHERE alarm_id = :id"), {"id": alarm_id})
    if result.rowcount == 0:
        return fail("告警不存在")
    return success({"alarm_id": alarm_id, "handled": 1}, "已标记为已处理")


@router.post("/alarms/{alarm_id}/advice")
def alarm_advice(alarm_id: int):
    with engine.connect() as conn:
        row = conn.execute(text(
            "SELECT a.alarm_id, a.plot_id, a.alarm_type, a.alarm_desc, a.alarm_time, a.handled, "
            "p.plot_name, c.crop_name, c.variety, f.farm_name "
            "FROM alarm a LEFT JOIN plot p ON p.plot_id = a.plot_id "
            "LEFT JOIN crop c ON c.crop_id = p.crop_id "
            "LEFT JOIN farm f ON f.farm_id = p.farm_id "
            "WHERE a.alarm_id = :id"
        ), {"id": alarm_id}).mappings().first()
    if not row:
        return fail("告警不存在")
    if not settings.DASHSCOPE_API_KEY:
        return fail("未配置大模型 Key")

    info = dict(row)
    prompt = (
        "你是智慧农场的农业植保与环境预警专家。请根据以下告警给出可执行建议：\n"
        f"- 告警类型：{info.get('alarm_type')}\n"
        f"- 告警说明：{info.get('alarm_desc')}\n"
        f"- 地块：{info.get('plot_name') or info.get('plot_id')}\n"
        f"- 作物：{info.get('crop_name') or ''} {info.get('variety') or ''}\n"
        f"- 农场：{info.get('farm_name') or ''}\n"
        "请用中文、分点回答：1. 可能原因；2. 立即处置措施；3. 后续预防/复查建议。"
        "涉及用药时说明适用作物、剂型和注意事项；不确定的内容不要编造。"
    )
    try:
        resp = requests.post(
            f"{settings.RAG_BASE_URL}/chat/completions",
            headers={
                "Authorization": f"Bearer {settings.DASHSCOPE_API_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "model": settings.RAG_QA_MODEL,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.3,
                "stream": False,
            },
            timeout=60,
        )
        resp.raise_for_status()
        answer = resp.json()["choices"][0]["message"]["content"]
        return success({"alarm_id": alarm_id, "advice": answer}, "建议已生成")
    except Exception as e:
        return fail(f"生成建议失败：{e}")
