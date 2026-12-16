# 训练模块 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在系统中上传 YOLO 数据集、一键训练、看曲线、按用户设定阈值决定是否允许上线。

**Architecture:** FastAPI 起独立子进程跑 ultralytics 训练，任务状态落 MySQL（`t_train_task` / `t_train_dataset`），前端轮询 `results.csv` 解析出的进度与曲线；训练产物注册进现有模型库，切换时后端二次校验 mAP 阈值。

**Tech Stack:** FastAPI + SQLAlchemy + MySQL 5.7+/8、ultralytics 8.4、Vue 3 + ECharts、无新依赖。

**Spec:** `docs/superpowers/specs/2026-11-01-training-module-design.md`

## Global Constraints

- 单卡环境，**同一时间只允许一个训练任务**（全局文件锁 + DB 状态双重保护）
- 严格 YOLO 格式：`images/` + `labels/`，标签 5 列，`0 < w,h ≤ 1`
- 阈值由用户填，默认 `0.50`；后端二次校验，不能靠前端绕过
- 未达阈值时 `POST /api/model/{id}/activate` 必须返回 400
- 数据集 zip ≤ 2GB；解压后 ≤ 10GB
- 训练不阻塞 API：全部 `subprocess.Popen`，`start_new_session=True` 以便杀进程组
- 训练目录 `server/data/train_runs/<task_id>/`，只保留最近 5 个
- 不允许新增 pip 依赖

## Review Focus

- zip 里标签与图片不同名（`a.jpg` ↔ `b.txt`）→ 校验必须报错并指名文件，而不是训练时才发现
- 标签 class id 超出 `names` 范围 → 必须在上传阶段拒绝，避免训练中途崩
- 训练进程被用户取消后子进程残留占显存 → cancel 必须杀进程组，并验证 GPU 释放
- 训练完成但 mAP 读取失败（results.csv 缺列）→ 任务标记 success 但 `passed=0`，不得默认放行
- 服务重启时 `running` 任务残留 → 启动时统一改 `interrupted`，不允许前端永远转圈

---

### Task 1: 数据集上传与校验

**Files:**
- Create: `server/app/service/train_service.py`
- Create: `server/app/api/train_api.py`
- Modify: `server/main.py`（注册 router）
- Test: `server/tests/test_train_dataset.py`

**Interfaces:**
- Produces:
  - `validate_dataset_dir(root: Path) -> dict` 返回 `{ok, classes, images, boxes, class_names, errors[]}`
  - `parse_zip(zip_path: Path, dest: Path) -> Path` 防 zip-slip 解压
  - `POST /api/train/datasets`（multipart `file`）→ `{code, data:{dataset_id, name, classes, images, boxes, class_names}}`

- [ ] **Step 1: 写失败测试**

```python
def test_reject_unpaired_label(tmp_path):
    img_dir = tmp_path / "images" / "train"; img_dir.mkdir(parents=True)
    lbl_dir = tmp_path / "labels" / "train"; lbl_dir.mkdir(parents=True)
    (img_dir / "a.jpg").write_bytes(b"x")
    (lbl_dir / "b.txt").write_text("0 0.5 0.5 0.2 0.2\n")
    r = validate_dataset_dir(tmp_path)
    assert r["ok"] is False
    assert any("a.jpg" in e for e in r["errors"])

def test_reject_class_id_out_of_range(tmp_path):
    ...  # 标签写 "5 ..." 但 names 只有 2 类
    r = validate_dataset_dir(tmp_path)
    assert r["ok"] is False

def test_clip_out_of_bounds_coord(tmp_path):
    ...  # 标签 w=1.2 → 自动裁剪为 1.0，ok=True 且 errors 里记录
```

- [ ] **Step 2: 跑测试确认失败**

Run: `cd server && python -m pytest tests/test_train_dataset.py -v`
Expected: FAIL — `No module named 'app.service.train_service'`

- [ ] **Step 3: 实现 `train_service.validate_dataset_dir` / `parse_zip`**

要点：遍历 `labels/**/*.txt`，每个 txt 找同名图（`jpg|jpeg|png|bmp|webp`）；坐标越界裁剪并计数；`names` 来源顺序为 `data.yaml` → 推断；错误信息带相对路径。

- [ ] **Step 4: 实现 `POST /api/train/datasets`**

上传 → 存 `server/data/datasets/<uuid>/raw.zip` → 解压校验 → 失败删除整个目录并返回 errors（HTTP 400）。

- [ ] **Step 5: 跑测试与手动验证**

Run: `pytest tests/test_train_dataset.py -v` → 3 passed
Run: `curl -F "file=@bad.zip" http://127.0.0.1:8001/api/train/datasets` → `{"code":400,...}` 且 `server/data/datasets/` 下无残留

- [ ] **Step 6: 提交**

```bash
git add server/app/service/train_service.py server/app/api/train_api.py server/main.py server/tests/test_train_dataset.py
git commit -m "feat(train): dataset upload with strict YOLO validation"
```

---

### Task 2: 训练任务表与启动/取消

**Files:**
- Create: `server/app/models/train.py`
- Modify: `server/app/models/__init__.py`, `server/app/api/train_api.py`, `server/app/service/train_service.py`
- Test: `server/tests/test_train_task.py`

**Interfaces:**
- Consumes: Task 1 的 `validate_dataset_dir`
- Produces:
  - `TrainTask`（表 `t_train_task`）、`TrainDataset`（表 `t_train_dataset`）
  - `start_training(db, dataset_id, base_model, preset, epochs, threshold) -> TrainTask`
  - `POST /api/train/start`、`POST /api/train/{id}/cancel`
  - 常量 `PRESETS = {"quick":30, "standard":120, "fine":300}`

- [ ] **Step 1: 写失败测试**

```python
def test_second_start_rejected(db):
    start_training(db, "ds1", "yolo26s", "quick", 30, 0.5)
    with pytest.raises(ValueError, match="已有训练任务在运行"):
        start_training(db, "ds2", "yolo26s", "quick", 30, 0.5)
```

- [ ] **Step 2: 跑测试确认失败**

Run: `pytest tests/test_train_task.py -v` → FAIL

- [ ] **Step 3: 建表**

```python
class TrainTask(Base):
    __tablename__ = "t_train_task"
    id = Column(String(32), primary_key=True)
    dataset_id = Column(String(32), nullable=False)
    status = Column(String(20), default="pending")   # pending/running/success/failed/canceled/interrupted
    progress = Column(Integer, default=0)
    total_epochs = Column(Integer, default=0)
    map50 = Column(Float); map50_95 = Column(Float)
    precision_ = Column(Float); recall_ = Column(Float)
    threshold = Column(Float, default=0.5)
    passed = Column(Integer, default=0)
    model_id = Column(String(32))
    error = Column(Text)
    created_at = Column(DateTime, default=datetime.now)
    finished_at = Column(DateTime)
```

- [ ] **Step 4: 实现 `start_training`**

抢锁（`threading.Lock`）、生成 `data.yaml`、构造命令

```
python -m ultralytics CUDA_VISIBLE_DEVICES=0  (实际用 os.environ)
ultralytics train model=<base>.pt data=<yaml> epochs=<n> batch=16 imgsz=640
  project=server/data/train_runs name=<task_id> exist_ok=True cache=ram cos_lr=True close_mosaic=10
```

`subprocess.Popen(..., stdout=log, stderr=STDOUT, start_new_session=True)`，记录 pid。

- [ ] **Step 5: 实现 cancel**

`os.killpg(os.getpgid(pid), SIGTERM)`，状态置 canceled；测试断言状态与 DB。

- [ ] **Step 6: 运行测试并提交**

Run: `pytest tests/test_train_task.py -v` → passed

```bash
git add server/app/models/train.py server/app/api/train_api.py server/app/models/__init__.py server/tests/test_train_task.py
git commit -m "feat(train): task table, start and cancel"
```

---

### Task 3: 进度轮询与曲线数据

**Files:**
- Modify: `server/app/service/train_service.py`, `server/app/api/train_api.py`
- Test: `server/tests/test_train_progress.py`

**Interfaces:**
- Produces:
  - `read_results(task_dir: Path) -> dict` → `{epochs:[], losses:{train_box:[],val_box:[]...}, metrics:{precision:[],recall:[],map50:[],map50_95:[]}}`
  - `GET /api/train/{id}` → 任务状态 + `progress/total_epochs/map50/status`
  - `GET /api/train/{id}/curves` → 上面的 `read_results` 结果

- [ ] **Step 1: 写失败测试**

```python
def test_read_results_from_csv(tmp_path):
    csv = tmp_path / "results.csv"
    csv.write_text("epoch,time,train/box_loss,metrics/mAP50(B)\n1,1.0,2.5,0.1\n2,2.0,2.0,0.2\n")
    r = read_results(tmp_path)
    assert r["epochs"] == [1, 2]
    assert r["metrics"]["map50"] == [0.1, 0.2]

def test_missing_columns_do_not_crash(tmp_path):
    csv = tmp_path / "results.csv"
    csv.write_text("epoch,time\n1,1.0\n")
    r = read_results(tmp_path)
    assert r["metrics"]["map50"] == []
```

- [ ] **Step 2: 跑测试确认失败** → FAIL

- [ ] **Step 3: 实现 `read_results`**

用 `csv.DictReader`，列名带 `(B)` 后缀，需 strip；缺失列返回空数组而不是抛异常。

- [ ] **Step 4: 后台监控线程**

训练进程中每 5s 读 `results.csv` 更新 `progress`；进程退出后解析最后一轮指标，写 `map50` 等，`passed = 1 if map50 >= threshold else 0`，状态 `success`；异常写 `failed` + error 尾部 500 字。

- [ ] **Step 5: 注册模型**

`passed` 无论真假都要 `model_service.add_model(best.pt)`，`model_id` 写回任务；未达标模型在 registry 里加 `"passed": 0` 字段。

- [ ] **Step 6: 测试 + 提交**

Run: `pytest tests/test_train_progress.py -v` → passed

```bash
git add server/app/service/train_service.py server/app/api/train_api.py server/tests/test_train_progress.py
git commit -m "feat(train): progress polling, curves and model registration"
```

---

### Task 4: 阈值门控（后端强制）

**Files:**
- Modify: `server/app/api/model_api.py`, `server/app/service/model_service.py`
- Test: `server/tests/test_model_gate.py`

**Interfaces:**
- Consumes: Task 3 写入的 `passed`
- Produces:
  - `POST /api/model/{id}/activate` 在 `passed == 0` 时返回 HTTP 400 `{"detail":"该模型 mAP50 0.31 未达阈值 0.50，不能上线"}`
  - `POST /api/model/{id}/threshold` body `{threshold: float}` → 重算 passed

- [ ] **Step 1: 写失败测试**

```python
def test_activate_blocked_when_below_threshold(client, db, model_below):
    r = client.post(f"/api/model/{model_below}/activate")
    assert r.status_code == 400
    assert "未达阈值" in r.json()["detail"]

def test_activate_allowed_after_threshold_lowered(client, model_below):
    client.post(f"/api/model/{model_below}/threshold", json={"threshold": 0.2})
    assert client.post(f"/api/model/{model_below}/activate").status_code == 200
```

- [ ] **Step 2: 跑测试确认失败** → FAIL

- [ ] **Step 3: 实现门控与阈值调整**

模型 registry JSON 里存 `map50 / threshold / passed`；`activate` 先读 registry 判断；`threshold` 接口重算并持久化，标记 `threshold_updated_at`。

- [ ] **Step 4: 测试通过并提交**

```bash
git add server/app/api/model_api.py server/app/service/model_service.py server/tests/test_model_gate.py
git commit -m "feat(model): enforce mAP50 threshold on activation"
```

---

### Task 5: 训练页（前端）

**Files:**
- Create: `web-v4/src/views/Train.vue`
- Modify: `web-v4/src/router.js`, `web-v4/src/App.vue`, `web-v4/src/api/client.js`
- Test: 手动（CDP 截图）

**Interfaces:**
- Consumes: Task 1–4 的四个接口
- Produces: 路由 `/train`

- [ ] **Step 1: 加接口封装**

```js
trainUpload: (fd) => post('/api/train/datasets', fd),
trainStart: (body) => post('/api/train/start', JSON.stringify(body), { 'Content-Type': 'application/json' }),
trainTask: (id) => req(`/api/train/${id}`),
trainCurves: (id) => req(`/api/train/${id}/curves`),
trainCancel: (id) => post(`/api/train/${id}/cancel`),
```

- [ ] **Step 2: 页面骨架**

`[开始新训练]` 按钮 → 点开才显示上传区（默认收起）。上传成功后显示校验结果：类别数 / 图片数 / 框数 / 类别 chips。

- [ ] **Step 3: 参数区**

基础模型（yolo26n/s/m）、档位（快速/标准/精细）、**mAP50 阈值输入框（默认 0.50，localStorage 记住上次值）**。

- [ ] **Step 4: 任务列表与轮询**

每 2s 轮询 `GET /api/train/{id}`；显示 `当前轮/总轮`、loss 变化、进度条；状态 `success` 且 `passed` 显示绿色「可上线」，否则红色「未达标」。

- [ ] **Step 5: 曲线弹窗（按钮隐藏式）**

`[查看训练数据]` 按钮 → 弹窗内两个图：损失曲线（train/val box_loss、cls_loss）、精度曲线（P/R/mAP50/mAP50-95），X 轴 Epoch，底部类别 chips。

- [ ] **Step 6: 手动验证并提交**

启动后在 `/train` 走完一次 quick 训练截图确认。

```bash
git add web-v4/src/views/Train.vue web-v4/src/router.js web-v4/src/App.vue web-v4/src/api/client.js
git commit -m "feat(web): training page with progress and curves"
```

---

### Task 6: 收尾（重启恢复、清理、文档）

**Files:**
- Modify: `server/main.py`, `server/app/service/train_service.py`, `README`（若存在）
- Test: `server/tests/test_train_housekeeping.py`

**Interfaces:**
- Produces: 启动时 `recover_interrupted(db)`；`prune_old_runs(keep=5)`

- [ ] **Step 1: 写失败测试**

```python
def test_running_becomes_interrupted_on_startup(db):
    ...  # 插入 running 任务，调用 recover_interrupted，断言变 interrupted

def test_prune_keeps_latest_five(tmp_path):
    ...  # 造 7 个目录，断言剩 5 个且是最新的
```

- [ ] **Step 2: 跑测试确认失败** → FAIL
- [ ] **Step 3: 实现两个函数并在 `main.py` 启动时调用**
- [ ] **Step 4: 测试通过并提交**

```bash
git add server/tests/test_train_housekeeping.py server/main.py server/app/service/train_service.py
git commit -m "feat(train): startup recovery and run pruning"
```

---

## 验收（对齐 Spec 第 15 节）

| # | 验收项 | 由哪个任务保证 |
|---|---|---|
| 1 | 合规数据集能上传并返回统计 | Task 1 |
| 2 | 不合规 zip 报错且无残留 | Task 1 |
| 3 | 训练可启动、可见进度 | Task 2 + 3 |
| 4 | 完成后模型出现在模型管理 | Task 3 |
| 5 | 未达标不可切换（后端 400） | Task 4 |
| 6 | 刷新页面进度不丢 | Task 2（状态在 DB） |
| 7 | 训练结束线上识别恢复 | Task 6（清理与恢复） |
