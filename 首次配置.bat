@echo off
chcp 65001 >nul
cd /d "%~dp0"

if not exist "server\.venv\Scripts\python.exe" (
  echo [1/3] 创建 Python 虚拟环境并安装后端依赖...
  python -m venv server\.venv
  server\.venv\Scripts\python.exe -m pip install --upgrade pip
  server\.venv\Scripts\python.exe -m pip install -r server\requirements.txt
) else (
  echo [1/3] Python 虚拟环境已存在
)

if not exist "web-v4\node_modules" (
  echo [2/3] 安装 web-v4 依赖...
  pushd web-v4
  call npm install
  popd
) else (
  echo [2/3] web-v4 依赖已存在
)

if not exist "farm-3d\node_modules" (
  echo [3/3] 安装 farm-3d 依赖...
  pushd farm-3d
  call npm install
  popd
) else (
  echo [3/3] farm-3d 依赖已存在
)

if not exist "server\.env" (
  copy "server\.env.example" "server\.env" >nul
  echo.
  echo 已生成 server\.env，请填写 MySQL 密码和 DeepSeek Key 后保存。
  notepad "server\.env"
)

echo.
echo 配置完成。以后双击“启动项目.bat”即可。
pause
