"""向量检索：加载本地向量库，按余弦相似度召回相关农技资料。

索引由离线脚本生成（chunks_zh.json + vectors_zh.npy），这里只做查询。
"""
import json
import re
import threading
from typing import Optional

import numpy as np
import requests

from app.core.config import settings

_lock = threading.Lock()
_chunks: Optional[list] = None
_matrix: Optional[np.ndarray] = None


def _load() -> tuple[list, np.ndarray]:
    """懒加载索引（首次调用时读盘，之后常驻内存）。"""
    global _chunks, _matrix
    with _lock:
        if _chunks is None or _matrix is None:
            base = settings.vstore_path
            _chunks = json.loads((base / "chunks_zh.json").read_text(encoding="utf-8"))
            m = np.load(base / "vectors_zh.npy").astype(np.float32)
            m = m / np.linalg.norm(m, axis=1, keepdims=True)
            _matrix = m
        return _chunks, _matrix


STOPWORDS = {
    '怎么', '么防', '防治', '如何', '什么', '可以', '请问', '病怎', '么治',
    '怎样', '方法', '治疗', '咋办', '怎么治', '怎么防', '一下', '告诉',
}


def _bigrams(text: str) -> list[str]:
    text = re.sub(r'[^\u4e00-\u9fffA-Za-z0-9]+', '', text or '').lower()
    if len(text) < 2:
        return [text] if text else []
    return [text[i:i + 2] for i in range(len(text) - 1)]


def retrieve(
    query: str,
    crop: Optional[str] = None,
    top_k: Optional[int] = None,
    title_hint: Optional[str] = None,
) -> list[dict]:
    """关键词检索（不依赖 DashScope 向量）。

    DeepSeek 没有兼容的 embedding 接口，这里用中文二元组在本地 chunks 上打分；
    仍然保留 crop 过滤和 title_hint 加权，调用方无需改动。
    """
    tokens = [t for t in _bigrams(query) if t not in STOPWORDS]
    if not tokens:
        return []

    chunks, _ = _load()
    k = top_k or settings.RAG_TOP_K

    if crop:
        idx = [i for i, c in enumerate(chunks) if c.get("crop") == crop]
    else:
        idx = list(range(len(chunks)))
    if not idx:
        return []

    scored = []
    for i in idx:
        c = chunks[i]
        hay = ' '.join([
            str(c.get("title", "")),
            str(c.get("crop", "")),
            str(c.get("text", "")),
        ]).lower()
        score = sum(hay.count(t) for t in tokens)
        if title_hint and title_hint.lower() in str(c.get("title", "")).lower():
            score += 1.5
        if score > 0:
            scored.append((score, i))
    scored.sort(key=lambda x: x[0], reverse=True)

    return [
        {
            "score": round(float(score), 4),
            "text": chunks[i]["text"],
            "title": chunks[i]["title"],
            "crop": chunks[i]["crop"],
            "url": chunks[i].get("url", ""),
        }
        for score, i in scored[:k]
    ]


def build_context(hits: list[dict]) -> str:
    """把检索结果拼成给大模型的资料段。"""
    if not hits:
        return ""
    parts = []
    for i, h in enumerate(hits, 1):
        parts.append(f"【资料{i}】（作物：{h['crop']}／主题：{h['title']}）\n{h['text']}")
    return "\n\n---\n\n".join(parts)
