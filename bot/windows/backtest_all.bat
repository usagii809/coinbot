@echo off
rem 업비트에 있는 전체 기간(2017년~)으로 백테스트 + 연도별 수익률. 1~3분 걸려요.
chcp 65001 >nul
echo 전체 기간 백테스트 중... (1~3분)
call "%~dp0bot.bat" --backtest --days 0
pause
