@echo off
rem 전체 기간 1분봉을 연도별 파일로 저장 (1시간 남짓). 창을 닫아도 다시 실행하면 이어서 받아요.
chcp 65001 >nul
echo 1분봉 받는 중... 1시간 정도 걸려요. 봇(run.bat)은 그대로 둬도 돼요.
call "%~dp0bot.bat" --export-candles --unit 1
echo.
echo 위 경로의 파일들(bot\data\candles_KRW-BTC_1m_연도.csv.gz)을 Claude에게 첨부해 주세요.
pause
