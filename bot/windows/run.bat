@echo off
rem 봇 실행. 멈추면 10초 뒤 자동으로 다시 시작해요. 끄려면 이 창을 닫으세요.
chcp 65001 >nul
title coinbot (이 창을 닫으면 봇이 꺼져요)
:loop
call "%~dp0bot.bat"
echo.
echo [%date% %time%] 봇이 멈췄어요. 10초 뒤 다시 시작합니다. 끄려면 이 창을 닫으세요.
timeout /t 10 /nobreak >nul
goto loop
