# 后端交接说明（给接手的 GPT / 开发者）

> 前端可以整个丢掉重做，后端一行不用改。下面的接口、路径、启动方式都是实测通过的。

---

## 1. 绝对路径

```
项目根目录
C:\Users\lucifer\Desktop\基于YOLO26的农作物病虫害叶片识别系统(FastAPI+Vue3)\项目源码\

├── server\                ← 后端（FastAPI），要交接的就是这个
├── train_project\         ← YOLO 训练产物与权重
└── HANDOFF.md             ← 本文档
```

后端根：

```
C:\Users\lucifer\Desktop\基于YOLO26的农作物病虫害叶片识别系统(FastAPI+Vue3)\项目源码\server
```

启动命令（在该目录下）：

```bat
python -m uvicorn main:app --host 127.0.0.1 --port 8001
```

依赖：`server\requirements.txt`
密钥与配置：`server\.env`（含 `DASHSCOPE_API_KEY`，不要外传）

---

## 2. 目录与文件职责

```
server\
├── main.py                     FastAPI 入口：注册路由、建表、CORS、挂载 /uploads
├── .env                        环境变量（数据库、DashScope Key、模型路径）
├── requirements.txt
├── import_sql.py               初始化脚本（灌 t_disease 等基础数据）
│
├── app\api\                    接口层（每个文件一个 router）
│   ├── detect.py               图片 / 视频检测
│   ├── realtime.py             摄像头实时检测（WebSocket）
│   ├── chat.py                 智能问答（SSE 流式）+ 语音转文字
│   ├── record.py               检测记录分页 / 详情 / 导出 Excel
│   ├── stats.py                统计（总览、趋势、类别 TOP、类型占比、最新）
│   ├── graph.py                知识图谱数据 + 图谱检索
│   ├── library.py              病虫害图鉴（列表 / 详情）
│   ├── pesticide.py            药剂资料（列表 / 详情）
│   └── insight.py              数据洞察（覆盖率、完整度、查询趋势）
│
├── app\service\                业务层
│   ├── yolo_service.py         YOLO26 推理封装
│   ├── severity.py             病斑面积占比 → 严重程度 / 风险等级
│   ├── rag.py                  向量检索（numpy 余弦相似度）
│   ├── qa.py                   提示词组装、意图识别、流式回答
│   ├── kg.py                   知识图谱构建与检索（页面与问答共用）
│   ├── asr.py                  语音转文字（DashScope qwen3-asr-flash，依赖 ffmpeg）
│   └── file_service.py         上传落盘 / 路径转换
│
├── app\models\                 SQLAlchemy 模型
│   ├── disease.py              t_disease（病害知识库，30 条）
│   ├── detect.py               t_detect_record / t_detect_detail
│   └── chat.py                 t_chat_message（会话）
│
├── app\core\config.py          配置读取（模型路径、RAG 参数、Key）
├── app\db\session.py           数据库连接
│
└── data\vstore\
    ├── chunks_zh.json          知识库切片（930 条，1.45 MB）
    └── vectors_zh.npy          对应向量（1024 维，3.63 MB）
```

模型权重：

```
server\train_project\runs_retrain\yolo26s_cos120\weights\best.pt
```

（路径写在 `app\core\config.py` 的 `MODEL_PATH`）

---

## 3. 接口清单（全部实测 200）

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/detect/image` | 图片检测，返回 boxes + severity + knowledge |
| POST | `/api/detect/video` | 视频检测，返回 task_id |
| GET | `/api/detect/video/progress?task_id=` | 视频任务进度 |
| GET | `/api/detect/model` | 模型名与类别数 |
| WS | `/api/detect/realtime` | 实时检测，上传 base64 帧 |
| POST | `/api/chat/ask` | SSE 流式问答（事件：intent / detection / retrieval / token / done） |
| POST | `/api/chat/asr` | 语音转文字（multipart `audio`） |
| GET | `/api/chat/history?session_id=` | 历史消息 |
| DELETE | `/api/chat/session/{id}` | 清空会话 |
| GET | `/api/graph` | 图谱数据 `{nodes, links, categories, stat}` |
| GET | `/api/graph/query?q=` | 图谱检索 `{ids, facts}` |
| GET | `/api/library/list?q=&crop=` | 图鉴列表 |
| GET | `/api/library/{class_id}` | 图鉴详情（含 neighbors） |
| GET | `/api/pesticide/list?q=` | 药剂列表 |
| GET | `/api/pesticide/{name}` | 药剂详情（适用病害 + 原文） |
| GET | `/api/insight` | 洞察数据（totals / crop_coverage / categories / completeness / query_trend） |
| GET | `/api/record/page?page=&page_size=&keyword=&detect_type=` | 记录分页 |
| GET | `/api/record/{id}` | 记录详情 |
| GET | `/api/record/export/excel` | 导出 Excel |
| GET | `/api/stats/overview` | `{detect_today, detect_total, target_total, class_total}` |
| GET | `/api/stats/trend?days=7` | `{labels[], values[]}` |
| GET | `/api/stats/top-class` | `[{name, value}]` |
| GET | `/api/stats/type-ratio` | `[{name, value}]` |
| GET | `/api/stats/latest` | 最新记录数组 |

**注意**：写前端时容易踩的坑——统计接口名是 `top-class` 和 `type-ratio`，不是 `top` / `type`；视频进度是 `/api/detect/video/progress?task_id=`，不是路径参数。

所有成功响应统一包一层：

```json
{ "code": 200, "msg": "操作成功", "data": {...} }
```

---

## 4. 关键数据与能力

| 项 | 内容 |
|---|---|
| 模型 | YOLO26s，**30 类 / 13 种作物**，mAP50 0.378，top-1 54.6% |
| 知识库 | 930 条切片 + 1024 维向量（DashScope text-embedding-v3） |
| 病害表 | `t_disease` 30 条（18 种病害 + 12 个健康类） |
| 图谱 | 154 节点 / 150 边，类型：作物 / 病害 / 症状 / 药剂 / 防治措施 |
| 严重程度 | 框内 HSV 病斑占比 → 轻(<5%) / 中(5–20%) / 重(>20%) |
| 风险 | 病害固有等级 × 严重程度 → 低 / 中 / 高 / 极高 |
| 问答链路 | 意图识别 → 图谱一跳 → 向量检索 → （都不中才联网）→ 流式回答 |
| 数据库 | MySQL 3306，库名 `db_plant_diseases`，账号 root/123456 |

---

## 5. 环境依赖（重要）

1. **Python 依赖**：`pip install -r requirements.txt`（含 fastapi、ultralytics、opencv、sqlalchemy、pymysql、numpy）
2. **ffmpeg**：语音转文字要用，已装在
   `C:\Users\lucifer\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_...\bin\ffmpeg.exe`
   代码里有 rglob 兜底查找，不在 PATH 也能跑
3. **端口**：后端 8001；前端建议用 5173，需把 `/api` 和 `/uploads` 代理到 8001
4. **中文路径**：项目路径含中文，Vite 必须开 `watch: { usePolling: true }`，否则热更新会 EBUSY 崩

---

## 6. 已完成 vs 未完成

**后端已完成**

- 图片 / 视频 / 实时三种检测
- 严重程度与风险等级
- RAG 知识库检索 + 图谱检索 + 联网兜底
- 流式问答、语音转文字
- 图鉴 / 药剂 / 图谱 / 洞察四套数据接口
- 检测记录、统计、导出

**未完成 / 待做**

- 前端界面（已全部删除，后端当前无任何页面，只提供 API）
- 视频内容理解（抽帧 + 多模态模型描述）
- 图谱的实体靠正则从 `t_disease` 抽取，覆盖只有 30 条病害，未接入 UC IPM 的 930 条语料
- `t_disease` 没有"发生规律"字段，图鉴页该栏为空

---

## 7. 给接手者的建议顺序

1. 先跑通后端：`uvicorn main:app --port 8001`，打开 `http://127.0.0.1:8001/docs` 看 Swagger
2. 用 curl 或 Swagger 各打一次接口，确认返回结构
3. 自建前端（当前目录已无任何前端代码），把 `/api` 代理到 8001
4. 页面优先级：识别上传 → 问答 → 图鉴 → 图谱 → 洞察 → 药剂

