import logging
from datetime import datetime, timedelta
from django.utils import timezone
from django.conf import settings
from twilio.rest import Client
from healthcare.models import Appointment

logger = logging.getLogger(__name__)

def send_sms_notification(phone_number, message):
    """Send SMS using Twilio"""
    try:
        # Format phone number for India if country code is missing
        if not phone_number.startswith('+'):
            phone_number = '+91' + str(phone_number)
        
        client = Client(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN)
        
        twilio_message = client.messages.create(
            body=message,
            from_=settings.TWILIO_PHONE_NUMBER,
            to=phone_number
        )
        
        print(f"\n✅ SMS sent to {phone_number} | SID: {twilio_message.sid}")
        return True
    except Exception as e:
        print(f"\n❌ Twilio Error: {str(e)}")
        return False

def send_appointment_reminders():
    """
    Since there is no 'appointment_time' field, we send 
    reminders to everyone scheduled for TODAY who hasn't been served.
    """
    now = timezone.now()
    today = now.date()
    
    print(f"\n🔍 Running Reminders for: {today}")

    # FILTER FIX: We use 'is_serving=False' since 'reminder_sent' isn't in your model yet
    # If you add 'reminder_sent' to your model, add it to this filter.
    upcoming_appointments = Appointment.objects.filter(
        appointment_date=today,
        status__in=['confirmed', 'pending'],
        is_serving=False
    )
    
    count = upcoming_appointments.count()
    print(f"📊 Found {count} active appointments today.")
    
    if count == 0:
        return "No reminders needed"

    for appointment in upcoming_appointments:
        patient = appointment.patient
        doctor = appointment.doctor
        
        # Safely get phone (checks Patient model)
        phone = getattr(patient, 'phone', None)
        if not phone:
            print(f"⚠️ Skipping: No phone for {patient.user.username}")
            continue

        # MESSAGE FIX: Removed 'appointment_time' as it doesn't exist
        message = f"""🩺 Orthoc Healthcare Reminder

Dear {patient.user.get_full_name()},

You have an appointment today with Dr. {doctor.user.get_full_name()}.

🔢 Token: #{appointment.token_number}
🏥 Department: {doctor.department.name}
📍 Status: Please check the Live Dashboard for your AI Estimated Time.

Please arrive at least 15 minutes before your estimated turn."""
        
        success = send_sms_notification(phone, message)
        
        if success:
            # NOTE: These will only work if you add the fields to models.py
            if hasattr(appointment, 'reminder_sent'):
                appointment.reminder_sent = True
                appointment.reminder_sent_at = now
                appointment.save()

    return f"Processed {count} reminders"