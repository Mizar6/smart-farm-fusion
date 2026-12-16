# 智慧农场 · 农作物病虫害识别与数字孪生平台

这是把禾鉴病虫害识别、知识库、AI 问答、模型管理和智慧农场 8 张表、登录、告警处理、3D 数字孪生大屏融合后的项目。

## 功能

- 登录系统（`admin / admin`）
- 总览：智慧农场 8 张课程设计报告表
- 智慧农场大屏：3D 数字孪生农场 + 环境检测，田间摄像头/探针
- 告警处理：温度/湿度/CO2/土壤pH/光照告警，已处理/未处理，大模型建议
- 智能识别：图片 / 视频 / 实时摄像头
- AI 问答：DeepSeek + 知识库检索
- 知识库、模型管理
- 检测记录

## 仓库结构

```
.
├── server/                    FastAPI 后端（8001）
├── web-v4/                    禾鉴前端（Vue 3 / Vite，5176）
├── farm-3d/                   3D 数字孪生大屏（Three.js / Vite，5181）
├── 示例素材/                  病虫害图片、视频、权重、训练集配置
├── 启动项目.bat               一键启动
├── 首次配置.bat               一键安装依赖、生成 .env
└── README.md
```

## 环境要求

- Windows 10/11
- Python 3.11+
- Node.js 18+（建议 20+）
- MySQL 8.x，数据库名 `cropdisease`

## 首次运行

1. 将本仓库克隆到本地，进入项目根目录。
2. 在 MySQL 中导入 `server/data/init_db.sql`。
3. 双击 `首次配置.bat`：
   - 创建 `server/.venv` 并安装 Python 依赖
   - 安装 `web-v4`、`farm-3d` 的 npm 依赖
   - 生成 `server/.env` 并打开记事本
4. 在 `server/.env` 里填写你的 MySQL 密码和 DeepSeek Key，保存。
5. 双击 `启动项目.bat`，脚本会启动：
   - 后端 `http://127.0.0.1:8001/`
   - 前端 `http://127.0.0.1:5176/`
   - 3D 大屏 `http://127.0.0.1:5181/`
   并自动打开前端页面。

> 没有 `server/.env` 或没有配置数据库时，后端会启动失败。首次配置会生成示例文件，**不要把真实的 `.env` 提交到 GitHub**。

## 手动启动（可选）

```powershell
# 后端
cd server
.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8001

# 前端
cd web-v4
npm install
npm run dev -- --host 127.0.0.1

# 3D 大屏
cd farm-3d
npm install
npm run dev -- --host 127.0.0.1
```

## 账号

- 用户名：`admin`
- 密码：`admin`

## 密钥与配置

- 真实 `.env` 已被 `.gitignore` 忽略，不会提交。
- 仓库只保留 `server/.env.example`。
- 代码里变量名 `DASHSCOPE_API_KEY` 是历史遗留名称，现在填的是 DeepSeek Key。

## 素材与训练集

- `示例素材/` 包含从禾鉴项目和当前病虫害项目整理的图片、视频、模型权重。
- 禾鉴的训练集（1863 张训练图 / 465 张验证图）没有随项目或 GitHub 仓库提供；仓库里只有 `plantdiseases.yaml` 和说明，详见 `示例素材/训练集/未找到训练集.txt`。

## 说明

- 3D 大屏已经去掉牛舍、动物和“畜牧存栏”，原来的畜牧区改成了田块。
- 田间每块地都有摄像头和土壤探针；点击探针可看土壤温度、水分、盐分、pH、氮磷钾。
- 3D 大屏右侧栏已移除，大屏全屏显示。
