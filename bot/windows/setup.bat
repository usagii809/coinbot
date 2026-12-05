@echo off
rem 처음 한 번만: 가상환경을 만들고 패키지를 설치하고 config.yaml을 만들어요.
chcp 65001 >nul
cd /d "%~dp0.."
where python >nul 2>nul
if errorlevel 1 (
  echo [오류] Python을 찾을 수 없어요. python.org에서 설치할 때 "Add python.exe to PATH"를 체크했는지 확인하세요.
  pause
  exit /b 1
)
if not exist .venv (
  echo 가상환경 만드는 중...
  python -m venv .venv
  if errorlevel 1 ( echo [오류] 가상환경을 만들지 못했어요. & pause & exit /b 1 )
)
echo 패키지 설치 중... (1~3분)
.venv\Scripts\python -m pip install --upgrade pip >nul
.venv\Scripts\python -m pip install -r requirements.txt
if errorlevel 1 ( echo [오류] 패키지 설치에 실패했어요. 위 메시지를 캡처해 주세요. & pause & exit /b 1 )
if not exist data mkdir data
if not exist config\config.yaml (
  copy config\config.example.yaml config\config.yaml >nul
  .venv\Scripts\python -c "import pathlib;p=pathlib.Path(r'config\config.yaml');p.write_text(p.read_text(encoding='utf-8').replace('data_dir: /data','data_dir: data'),encoding='utf-8')"
  echo config\config.yaml 을 만들었어요.
)
echo.
echo 설치 끝. secrets 폴더에 firebase_service_account.json 을 넣은 뒤 windows\check.bat 를 실행하세요.
pause
