from django.contrib import admin
from .models import Patient, Doctor, Appointment, Department

@admin.register(Patient)
class PatientAdmin(admin.ModelAdmin):
    list_display = ['id', 'user', 'phone', 'blood_group', 'created_at']
    list_filter = ['blood_group', 'created_at']
    search_fields = ['user__username', 'user__first_name', 'user__last_name', 'phone']
    readonly_fields = ['created_at']

@admin.register(Doctor)
class DoctorAdmin(admin.ModelAdmin):
    list_display = ['id', 'user', 'department', 'experience', 'is_available']
    list_filter = ['department', 'is_available', 'experience']
    search_fields = ['user__username', 'user__first_name', 'user__last_name', 'qualification']
    readonly_fields = ['created_at']  # Remove 'updated_at' if it doesn't exist

@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ['id', 'name', 'description', 'created_at']
    search_fields = ['name']
    readonly_fields = ['created_at']  # Remove 'updated_at' if it doesn't exist

@admin.register(Appointment)
class AppointmentAdmin(admin.ModelAdmin):
    list_display = ['id', 'patient', 'doctor', 'appointment_date', 'priority', 'status', 'token_number', 'created_at']
    list_filter = ['status', 'priority', 'appointment_date', 'doctor']
    search_fields = ['patient__user__username', 'doctor__user__username', 'symptoms']
    readonly_fields = ['token_number', 'created_at']  # Remove 'updated_at' if it doesn't exist