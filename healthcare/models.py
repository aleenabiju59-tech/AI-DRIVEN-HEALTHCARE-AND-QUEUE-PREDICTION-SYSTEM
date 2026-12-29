from django.db import models
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from datetime import date, timedelta
import datetime
from django.utils import timezone

class Patient(models.Model):
    BLOOD_GROUP_CHOICES = [
        ('A+', 'A+'), ('A-', 'A-'),
        ('B+', 'B+'), ('B-', 'B-'),
        ('AB+', 'AB+'), ('AB-', 'AB-'),
        ('O+', 'O+'), ('O-', 'O-'),
    ]
    
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    phone = models.CharField(max_length=15)
    address = models.TextField()
    date_of_birth = models.DateField(null=True, blank=True)
    blood_group = models.CharField(max_length=5, choices=BLOOD_GROUP_CHOICES, blank=True)
    emergency_contact = models.CharField(max_length=15)
    created_at = models.DateTimeField(auto_now_add=True)
    
    def __str__(self):
        return f"{self.user.get_full_name()} - {self.phone}"

class Department(models.Model):
    name = models.CharField(max_length=100)
    description = models.TextField()
    icon = models.CharField(max_length=50, default='fa-hospital-o')
    created_at = models.DateTimeField(auto_now_add=True)
    
    def __str__(self):
        return self.name

class Doctor(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    department = models.ForeignKey(Department, on_delete=models.CASCADE)
    qualification = models.CharField(max_length=200)
    experience = models.IntegerField(default=0)
    consultation_fee = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    is_available = models.BooleanField(default=True)
    max_appointments_per_day = models.IntegerField(default=20)
    available_days = models.CharField(max_length=100, default='Monday,Tuesday,Wednesday,Thursday,Friday')
    created_at = models.DateTimeField(auto_now_add=True)
    consul_start1=models.TimeField(null=True,blank=True)
    consul_end1=models.TimeField(null=True,blank=True)
    consul_start2=models.TimeField(null=True,blank=True)
    consul_end2=models.TimeField(null=True,blank=True)
    
    def __str__(self):
        return f"Dr. {self.user.get_full_name()} - {self.department.name}"

from django.db import models
from django.core.exceptions import ValidationError
from datetime import datetime, timedelta
from django.utils import timezone
class Appointment(models.Model):
    PRIORITY_CHOICES = [
        ('emergency', 'Emergency'),
        ('urgent', 'Urgent'),
        ('regular', 'Regular'),
    ]
    
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('confirmed', 'Confirmed'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled'),
    ]

    is_serving = models.BooleanField(default=False)
    served_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE)
    doctor = models.ForeignKey(Doctor, on_delete=models.CASCADE)
    
    appointment_date = models.DateField()
    symptoms = models.TextField()
    priority = models.CharField(max_length=20, choices=PRIORITY_CHOICES, default='regular')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    
    # Critical: Keep null=True
    token_number = models.IntegerField(null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    reminder_sent = models.BooleanField(default=False)
    reminder_sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['appointment_date', 'token_number']
        unique_together = ['doctor', 'appointment_date', 'token_number']

    def clean(self):
        # ... (Availability and max limit validation as you have it)
        pass

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Token {self.token_number}: {self.patient.user.first_name}"
class Feedback(models.Model):
    RATING_CHOICES = [
        (1, '1 - Poor'),
        (2, '2 - Fair'),
        (3, '3 - Good'),
        (4, '4 - Very Good'),
        (5, '5 - Excellent'),
    ]
    
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name='feedbacks')
    doctor = models.ForeignKey(Doctor, on_delete=models.CASCADE, related_name='feedbacks')
    appointment = models.OneToOneField(Appointment, on_delete=models.CASCADE, related_name='feedback', null=True, blank=True)
    rating = models.PositiveSmallIntegerField(choices=RATING_CHOICES)
    comment = models.TextField()
    is_anonymous = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"Feedback from {self.patient.user.get_full_name()} to Dr. {self.doctor.user.get_full_name()} - {self.rating}★"
    
from django.db import models, transaction
from django.db.models import Case, When, Value, IntegerField
from django.utils import timezone
class Tokens(models.Model):
    app = models.ForeignKey('Appointment', on_delete=models.CASCADE)
    token_number = models.IntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    @classmethod
    def resequence_day_queue(cls, doctor, date):
        with transaction.atomic():
            # 1. Fetch current active appointments
            day_tokens = cls.objects.filter(
                app__doctor=doctor,
                app__appointment_date=date,
                app__status__in=['pending', 'confirmed']
            ).select_related('app')

            # 2. Sort by Priority then Time
            sorted_tokens = day_tokens.annotate(
                priority_val=Case(
                    When(app__priority='emergency', then=Value(1)),
                    When(app__priority='urgent', then=Value(2)),
                    When(app__priority='regular', then=Value(3)),
                    default=Value(4),
                    output_field=IntegerField(),
                )
            ).order_by('priority_val', 'app__created_at')

            # 3. THE FIX: Clear all tokens for this doctor/date to None FIRST
            # Using .update() on the queryset is a single SQL command.
            # This empties all "seats" so the loop below doesn't crash.
            cls.objects.filter(app__doctor=doctor, app__appointment_date=date).update(token_number=None)
            from .models import Appointment
            Appointment.objects.filter(doctor=doctor, appointment_date=date).update(token_number=None)

            # 4. Re-assign sequentially
            for index, token in enumerate(sorted_tokens, start=1):
                # We use .filter().update() to avoid triggering signals again
                cls.objects.filter(pk=token.pk).update(token_number=index)
                Appointment.objects.filter(pk=token.app.pk).update(token_number=index)
from django.db.models.signals import post_save
from django.dispatch import receiver

from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils import timezone
from .models import Appointment, Tokens
@receiver(post_save, sender=Appointment)
def update_token_queue(sender, instance, created, **kwargs):
    if created:
        # 1. Cleanup missed appointments from yesterday
        Appointment.objects.filter(
            appointment_date__lt=timezone.now().date(),
            status__in=['pending', 'confirmed']
        ).delete()

        # 2. Create the token bridge (get_or_create prevents duplicates)
        Tokens.objects.get_or_create(app=instance)
        
        # 3. Resequence
        Tokens.resequence_day_queue(instance.doctor, instance.appointment_date)