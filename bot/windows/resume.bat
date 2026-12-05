@echo off
rem 실전 주문 중지를 풀어요 (텔레그램 /resume 대신)
chcp 65001 >nul
call "%~dp0bot.bat" --resume
pause
