@echo off
rem 설정과 비밀값 검사 + 백테스트 한 번
chcp 65001 >nul
call "%~dp0bot.bat" --check
if errorlevel 1 ( echo [오류] 설정 검사 실패. 위 메시지를 캡처해 주세요. & pause & exit /b 1 )
echo.
echo 백테스트 중... (1~2분)
call "%~dp0bot.bat" --backtest
pause
