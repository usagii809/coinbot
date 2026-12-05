@echo off
rem 봇 명령 실행기. 예) windows\bot.bat --check   windows\bot.bat --backtest   windows\bot.bat --resume
chcp 65001 >nul
cd /d "%~dp0.."
set "BTCBOT_SECRETS_DIR=%CD%\secrets"
set "PYTHONPATH=%CD%\src"
set PYTHONUTF8=1
.venv\Scripts\python -m btcbot --config config\config.yaml %*
