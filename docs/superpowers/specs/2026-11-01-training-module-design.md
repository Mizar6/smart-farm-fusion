# 训练模块设计（上传数据集 → 自动训练 → 阈值门控上线）

日期：2026-11-01
状态：待确认

## 1. 意图与动因

现在换模型只能"从外面训好、人工拷进 `server/data/models`"。希望变成：

> 在系统里上传一个 YOLO 格式数据集 → 点开始训练 → 看着曲线跑完 → 指标达标才允许换成线上模型。

这样"模型迭代"闭环在系统内完成，答辩时也能演示完整链路。

## 2. 目标 / 非目标 / 反目标

**目标**
- 上传 zip（严格 YOLO 格式）后自动校验、自动生成 `data.yaml`
- 一键训练，实时看进度与曲线（训练/验证损失、Precision/Recall/mAP）
- 训练产物自动注册进「模型管理」，可一键切换
- **指标门控**：mAP50 未达阈值不允许替换线上模型，只能留作备用

**非目标**
- 不做超参搜索、不做 AutoML
- 不做多机/多卡分布式
- 不做数据集在线标注（标注仍在外部完成）

**反目标**（做到就算失败）
- 训练把线上识别搞挂（占满显存导致识别报错）
- 训练失败后留下脏文件、脏任务记录
- 未达标模型能被误切换上线

## 3. 约束（来自当前环境）

| 项 | 值 |
|---|---|
| GPU | RTX 4070 SUPER，12GB，CUDA 可用 |
| 训练框架 | ultralytics 8.4.191 / torch 2.14.1+cu126 |
| 参考耗时 | yolo26s、1863 张、120 轮 ≈ **35 分钟** |
| 磁盘 | C 盘剩余 24.8 GB —— 数据集与 runs 需要清理策略 |
| 并发 | 单卡，**同一时间只允许一个训练任务** |
| 服务 | FastAPI（8001）+ Vue（5176），现有 `video_tasks` 已用"后台线程 + 内存任务表"模式 |

## 4. 方案对比

| 方案 | 做法 | 优点 | 缺点 | 结论 |
|---|---|---|---|---|
| **A 子进程 + 日志/CSV 轮询** | FastAPI 用 `subprocess` 起 `yolo train`，输出写日志；任务状态存 DB；前端轮询 | 简单、与现有视频任务同构；进程隔离，训练崩了不影响主服务 | 单任务（加锁解决） | **采用** |
| B Celery/RQ + Redis | 正规队列 | 可扩展 | 单机单卡也要排队；引入 Redis 违背"少依赖" | 否 |
| C 只做脚本 | 你放数据我手跑 | 今天就能用 | 没界面，无法演示 | 否 |

**选 A 的理由**：与已有 `video_tasks` 模式一致，代码量最小；训练在独立进程里跑，OOM 或崩溃不会带崩 API。

## 5. 数据流

```
前端「训练」页
  └─ POST /api/train/upload (zip)
        ├─ 解压到 server/data/datasets/<dataset_id>/
        ├─ 校验：images/labels 配对、标签格式(5 列)、class id 范围、类别名
        ├─ 生成 data.yaml（严格 YOLO：path/train/val/names）
        └─ 返回 {dataset_id, 类别数, 图片数, 各类框数}
  └─ POST /api/train/start {dataset_id, base_model, preset, epochs}
        ├─ 抢训练锁（已有任务 → 400）
        ├─ 建 t_train_task 记录(status=pending)
        └─ 起 subprocess：python -m ultralytics ... train
  └─ GET /api/train/{task_id}   轮询
        └─ 解析 results.csv + 日志 → {epoch, epochs, losses[], metrics[], status}
  └─ 训练结束
        ├─ 读 best.pt 指标（mAP50 / mAP50-95 / P / R）
        ├─ mAP50 ≥ 阈值 → passed=true，允许「切换启用」
        └─ 注册进模型管理（model_service.add_model），标记来源=训练
```

## 6. 存储布局

```
server/data/
├── datasets/<dataset_id>/          # 解压后的严格 YOLO 数据集
│   ├── images/{train,val}/
│   ├── labels/{train,val}/
│   └── data.yaml                   # 自动生成
├── train_runs/<task_id>/           # ultralytics project 目录
│   ├── results.csv                 # 进度来源
│   ├── train.log                   # 原始输出
│   └── weights/{best,last}.pt
└── models/<model_id>.pt            # 现有模型库（训练完成后复制进来）
```

清理策略：`train_runs` 只保留最近 5 次；数据集可手动删除（提供一个删除接口）。

## 7. 数据库

```sql
t_train_task (
  id            VARCHAR(32) PK,
  dataset_id    VARCHAR(32),
  dataset_name  VARCHAR(120),
  base_model    VARCHAR(40),      -- yolo26n / yolo26s / yolo26m
  preset        VARCHAR(20),      -- quick / standard / fine
  epochs        INT,
  batch         INT,
  imgsz         INT,
  status        VARCHAR(20),      -- pending/running/success/failed/canceled
  progress      INT,              -- 当前轮
  total_epochs  INT,
  map50         DOUBLE,
  map50_95      DOUBLE,
  precision_   DOUBLE,
  recall_      DOUBLE,
  threshold     DOUBLE,           -- 本次门控阈值
  passed        TINYINT,          -- 是否达标
  model_id      VARCHAR(32),      -- 训练后注册的模型 id
  error         TEXT,
  created_at    DATETIME,
  finished_at   DATETIME
)

t_train_dataset (
  id, name, zip_name, classes INT, images INT, boxes INT,
  class_names JSON, status VARCHAR(20), created_at DATETIME
)
```

## 8. 严格 YOLO 格式校验规则

必须满足，否则拒绝并指出具体行：

1. 根目录含 `images/` 与 `labels/`；支持 `train|val` 子目录，若无 `val` 则按 9:1 自动切分
2. 每张图有同名 `.txt`；允许空 txt（负样本），但数量 ≤ 10%
3. 每行 5 列：`class cx cy w h`，全部为数字，且 `0 < w,h ≤ 1`、`0 ≤ cx,cy ≤ 1`
4. class id 为连续整数 `0..N-1`，N ≤ 100
5. 类别名来自 `data.yaml:names`；缺省则用 `class_0..class_N`
6. 少量越界坐标（如 `1.0000001`）自动裁剪并计数上报

## 9. 训练参数（半自动：三档）

| 档位 | epochs | batch | imgsz | 适用 |
|---|---|---|---|---|
| 快速 quick | 30 | 16 | 640 | 先看能不能跑通 / 小数据集 |
| 标准 standard | 120 | 16 | 640 | 默认（与历史一致） |
| 精细 fine | 300 | auto | 640 | 数据量大、追求精度 |

固定超参继承 `retrain.py`：`optimizer=auto, lr0=0.01, cos_lr=True, cache=ram, close_mosaic=10`。
`base_model` 三选一：`yolo26n / yolo26s / yolo26m`（自动下载预训练权重到 `train_project/`）。
显存保护：显存不足（OOM）时自动把 batch 减半重试一次，并在任务里记录"已降 batch"。

## 10. 指标门控（阈值由用户决定）

- 阈值 **由用户自己填**，系统只提供默认值 **0.50**
- 三个位置都能改：
  1. **训练前**：上传后的参数区直接填 mAP50 阈值，随任务写入 `threshold`
  2. **训练后**：模型卡片上「调整阈值」→ 重新判定，并记录 `threshold_updated_at`
  3. **全局默认**：训练页保存上次使用的值，下次自动带出
- `map50 >= threshold` → `passed=1`：模型卡片出现「切换启用」
- 未达标 → 模型入库但标红「未达标」，切换接口**后端二次校验**并拒绝（不只靠前端隐藏按钮）
- 用户主动降低阈值后达标 → 允许切换，但模型卡片上标注「阈值已调整」
- 已上线模型不受影响，除非用户显式切换

## 11. 界面（按参考图）

**训练页 `/train`**

```
[开始新训练]  ← 主按钮，点了才展开上传区（默认收起）

最近任务列表
 ├─ 数据集名 · 档位 · 状态 · 当前轮/总轮 · mAP50
 └─ [查看训练数据]  ← 按钮式，点开弹窗（参考图样式）
```

**曲线弹窗**（点「查看训练数据」才出现，即用户要求的"按钮隐藏式"）

- 损失曲线：train/val 的 box_loss、cls_loss 各一条，X 轴 Epoch
- 精度曲线：Precision、Recall、mAP@0.5、mAP@0.5-0.95 四条
- 底部：类别标签 chips + 「查看训练数据」「查看测试数据」按钮
- 数据来源：后端 `/api/train/{id}/curves` 解析 `results.csv`

## 12. 失败与清理

| 场景 | 处理 |
|---|---|
| 数据集不合规 | 上传即拒绝，返回具体错误行号 |
| 训练进程崩溃 | 状态 failed + 错误尾部 500 字；保留 log 供排查 |
| 显存 OOM | 自动降 batch 重试一次，仍失败则 failed |
| 服务重启 | 任务表在 DB，重启后标记 `running` 为 `interrupted` |
| 取消 | 提供 `/api/train/{id}/cancel`，杀进程树 |
| 磁盘 | `train_runs` 保留最近 5 个；数据集单独可删 |

## 13. 风险

- **训练期间 GPU 被占用，线上识别变慢**：训练时前端顶栏显示"训练中"，并限制 batch；识别请求仍可用但耗时会上升
- **数据集来源合法性与体积**：zip 限 2GB，解压后限 10GB，超限拒绝

## 14. 留给实现者决定的部分

- 进度解析的具体正则（ultralytics 版本不同输出格式略有差异，需实测）
- 曲线弹窗用现有 ECharts 还是轻量 canvas
- 任务列表分页与排序

## 15. 验收标准

1. 上传合规数据集 → 返回类别数/图片数/各类框数
2. 上传不合规 zip → 明确报错，不留残留文件
3. 点开始训练 → 能看到轮次推进与 loss 变化
4. 训练完成 → 「模型管理」出现新模型，带 mAP 指标
5. **mAP 低于阈值时，切换按钮不可用，直接调接口也被拒绝**
6. 训练中刷新页面，进度不丢
7. 训练结束后线上识别恢复正常
