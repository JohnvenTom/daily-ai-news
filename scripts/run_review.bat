@echo off
set ROOT=%~dp0..
cd /d "%ROOT%"
if not exist logs mkdir logs
echo [%date% %time%] review stage start >> logs\review.log
python pipeline\run_daily.py --stage review --curate >> logs\review.log 2>&1
echo [%date% %time%] review stage exit=%errorlevel% >> logs\review.log
