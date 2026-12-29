@echo off
cd /d C:\Users\MOHEENU\OneDrive\Documents\Hospital_ai\Hospital_ai
call venv\Scripts\activate
python manage.py shell -c "from healthcare.cron import send_appointment_reminders; send_appointment_reminders()"
pause