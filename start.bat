@echo off
chcp 65001 > nul
cd /d "%~dp0"

echo Запуск DoCreatorAI...
call venv\Scripts\activate.bat
streamlit run app.py

pause