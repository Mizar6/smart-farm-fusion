"""模型注册与热切换。

把「用哪个权重」从写死的配置改成可切换的注册表：
- 权重文件放在 server/data/models/*.pt
- 元数据写 data/models.json
- 切换时重载单例，并同步类别映射
"""
import json
import shutil
import threading
import time
from pathlib import Path
from typing import Any, Optional

from ultralytics import YOLO

from app.core.config import settings

MODELS_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "models"

SERVER_ROOT = Path(__file__).resolve().parent.parent.parent


def _resolve_path(p) -> Path:
    """路径解析：绝对路径直接用；相对路径按 server 根目录拼（方便整体拷贝到别的电脑）。"""
    path = Path(p)
    if path.is_absolute():
        return path
    return (SERVER_ROOT / path).resolve()

META_FILE = MODELS_DIR / "models.json"

_lock = threading.Lock()
_model_cache: Optional[Any] = None
_current_id: Optional[str] = None


def _ensure() -> None:
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    if not META_FILE.exists():
        META_FILE.write_text(
            json.dumps({"models": [], "active": None}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )


def _read() -> dict:
    _ensure()
    return json.loads(META_FILE.read_text(encoding="utf-8"))


def _write(data: dict) -> None:
    _ensure()
    META_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _models() -> list[dict]:
    """注册表内容；首次运行时自动收录 config 里的默认权重。"""
    data = _read()
    if not data["models"]:
        default = settings.model_abs_path
        if default.exists():
            data["models"].append({
                "id": "default",
                "name": settings.MODEL_NAME,
                "file": default.name,
                "path": str(default),
                "class_num": 30,
                "size_mb": round(default.stat().st_size / 1024 / 1024, 1),
                "added_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                "note": "系统自带权重",
            })
            data["active"] = "default"
            _write(data)
    return data["models"]


def list_models() -> dict:
    data = _read()
    models = _models()
    return {
        "active": data.get("active"),
        "models": [{**m, "active": m["id"] == data.get("active")} for m in models],
    }


def _probe(path: Path) -> dict:
    """尝试加载权重，读出类别数与名称，失败抛异常。"""
    model = YOLO(str(path))
    names = model.names
    class_num = len(names)
    sample = [names[i] for i in sorted(names)[:6]]
    return {"class_num": class_num, "class_names": sample}


def add_model(file_name: str, content: bytes, name: str = "") -> dict:
    """保存权重并注册。非法权重会被拒绝且不留垃圾文件。"""
    _ensure()
    model_id = f"m{int(time.time())}"
    suffix = Path(file_name).suffix.lower()
    if suffix != ".pt":
        raise ValueError("只接受 .pt 权重文件")

    target = MODELS_DIR / f"{model_id}{suffix}"
    target.write_bytes(content)

    try:
        info = _probe(target)
    except Exception as exc:  # 加载失败：删掉文件，不污染注册表
        target.unlink(missing_ok=True)
        raise ValueError(f"权重无法加载：{exc}") from exc

    data = _read()
    entry = {
        "id": model_id,
        "name": name or Path(file_name).stem,
        "file": file_name,
        "path": str(target),
        "class_num": info["class_num"],
        "class_sample": info["class_names"],
        "size_mb": round(target.stat().st_size / 1024 / 1024, 1),
        "added_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    data["models"].append(entry)
    if not data.get("active"):
        data["active"] = model_id
    _write(data)
    return entry


def remove_model(model_id: str) -> None:
    data = _read()
    entry = next((m for m in data["models"] if m["id"] == model_id), None)
    if not entry:
        raise ValueError("模型不存在")
    if data.get("active") == model_id:
        raise ValueError("正在使用的模型不能删除，请先切换到其他模型")
    Path(entry["path"]).unlink(missing_ok=True)
    data["models"] = [m for m in data["models"] if m["id"] != model_id]
    _write(data)


def can_activate(entry: dict) -> tuple[bool, str]:
    """判断这个模型能不能上线（mAP50 阈值门控）。

    只对"训练产生的模型"生效：人工上传的模型没有 map50，视为不受门控。
    """
    if entry.get("source") != "train":
        return True, ""
    map50 = entry.get("map50")
    threshold = entry.get("threshold")
    if map50 is None:
        return False, "该模型没有 mAP50 指标（训练结果缺失），不能上线"
    if threshold is None:
        threshold = 0.5
    if float(map50) < float(threshold):
        return False, f"该模型 mAP50 {float(map50):.3f} 未达阈值 {float(threshold):.2f}，不能上线"
    return True, ""


def set_threshold(model_id: str, threshold: float) -> dict:
    """调整阈值并重新判定是否达标。"""
    _ensure()
    data = _read()
    for item in data["models"]:
        if item["id"] == model_id:
            item["threshold"] = float(threshold)
            map50 = item.get("map50")
            item["passed"] = 1 if (map50 is not None and float(map50) >= float(threshold)) else 0
            item["threshold_updated_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
            _write(data)
            return item
    raise ValueError("模型不存在")


def activate(model_id: str) -> dict:
    """切换当前模型：写注册表 + 清缓存，下次推理自动加载新权重。"""
    global _model_cache, _current_id
    data = _read()
    entry = next((m for m in data["models"] if m["id"] == model_id), None)
    if not entry:
        raise ValueError("模型不存在")
    ok, reason = can_activate(entry)
    if not ok:
        raise PermissionError(reason)
    if not _resolve_path(entry["path"]).exists():
        raise ValueError("权重文件丢失")

    data["active"] = model_id
    _write(data)

    with _lock:
        _model_cache = None
        _current_id = None
    return entry


def active_model() -> Any:
    """返回当前激活的模型实例（懒加载 + 缓存）。"""
    global _model_cache, _current_id
    with _lock:
        data = _read()
        active_id = data.get("active")
        entry = next((m for m in data["models"] if m["id"] == active_id), None)
        path = _resolve_path(entry["path"]) if entry else settings.model_abs_path

        if _model_cache is None or _current_id != str(path):
            _model_cache = YOLO(str(path))
            _current_id = str(path)
        return _model_cache


def active_meta() -> dict:
    data = _read()
    entry = next((m for m in data["models"] if m["id"] == data.get("active")), None)
    if not entry:
        return {"id": None, "name": settings.MODEL_NAME, "class_num": 0}
    return entry

def update_entry(model_id: str, patch: dict) -> dict:
    """更新 registry 里某个模型的元数据（训练指标、阈值、是否达标）。"""
    _ensure()
    data = _read()
    for item in data["models"]:
        if item["id"] == model_id:
            item.update({k: v for k, v in (patch or {}).items() if k != "id"})
            _write(data)
            return item
    raise ValueError("模型不存在")