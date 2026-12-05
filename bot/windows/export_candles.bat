@echo off
rem 전체 기간 1시간봉을 bot\data\candles_KRW-BTC_1h.csv.gz 로 저장 (전략 연구용, 1~3분)
chcp 65001 >nul
call "%~dp0bot.bat" --export-candles
echo.
echo 위 경로의 파일을 Claude에게 첨부해 주세요.
pause
