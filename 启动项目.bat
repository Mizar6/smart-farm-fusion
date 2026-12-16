@echo off
chcp 65001 >nul
cd /d "%~dp0"

if not exist "server\.venv\Scripts\python.exe" call "%~dp0首次配置.bat"
if not exist "web-v4\node_modules" call "%~dp0首次配置.bat"
if not exist "farm-3d\node_modules" call "%~dp0首次配置.bat"

if not exist "server\.env" (
  echo 缺少 server\.env，请先运行“首次配置.bat”并填写配置。
  pause
  exit /b 1
)

echo 启动禾鉴后端（8001）...
start "智慧农场 API :8001" /D "%~dp0server" cmd /k ".venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8001"
echo 启动禾鉴前端（5176）...
start "智慧农场 Web :5176" /D "%~dp0web-v4" cmd /k "npm run dev -- --host 127.0.0.1"
echo 启动 3D 大屏（5181）...
start "智慧农场 3D :5181" /D "%~dp0farm-3d" cmd /k "npm run dev -- --host 127.0.0.1"

echo 等待服务启动...
timeout /t 6 >nul
start "" http://127.0.0.1:5176/
