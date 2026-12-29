from django.urls import path
from . import views

app_name = 'healthcare'

urlpatterns = [
    # Home
    path('', views.index, name='index'),
    
    # Authentication
    path('register/', views.register, name='register'),
    path('user-login/', views.user_login, name='user_login'),
    path('doctor-login/', views.doctor_login, name='doctor_login'),
    path('admin-login/', views.admin_login, name='admin_login'),
    path('logout/', views.user_logout, name='logout'),

    # User dashboard
    path('user-dashboard/', views.user_dashboard, name='user_dashboard'),
    path('book-appointment/', views.book_appointment, name='book_appointment'),
    path('my-appointments/', views.my_appointments, name='my_appointments'),
    path('cancel-appointment/<int:appointment_id>/', views.cancel_appointment, name='cancel_appointment'),
    path('profile/', views.profile, name='profile'),
    path('edit-profile/', views.edit_profile, name='edit_profile'),
    
    # Doctor Dashboard
    path('doctor-dashboard/', views.doctor_dashboard, name='doctor_dashboard'),
    path('doctor-appointments/', views.doctor_appointments, name='doctor_appointments'),
    path('doctor-update-appointment/<int:appointment_id>/', views.doctor_update_appointment, name='doctor_update_appointment'),
    path('doctor-patient/<int:patient_id>/', views.doctor_patient_detail, name='doctor_patient_detail'),
    path('doctor-patients/', views.doctor_patients, name='doctor_patients'),  # ← ADDED
    path('doctor-live-queue/', views.doctor_live_queue, name='doctor_live_queue'),
    path('start-serving/<int:appointment_id>/', views.start_serving, name='start_serving'),
    path('complete-serving/<int:appointment_id>/', views.complete_serving, name='complete_serving'),
    path('doctor-profile/', views.doctor_profile, name='doctor_profile'),
    path('doctor-edit-profile/', views.doctor_edit_profile, name='doctor_edit_profile'),

    # Admin Dashboard
    path('admin-dashboard/', views.admin_dashboard, name='admin_dashboard'),
    path('manage-appointments/', views.manage_appointments, name='manage_appointments'),
    path('assign-time-slot/<int:appointment_id>/', views.assign_time_slot, name='assign_time_slot'),
    path('manage-patients/', views.manage_patients, name='manage_patients'),
    path('manage-doctors/', views.manage_doctors, name='manage_doctors'),

    # Add these to your healthcare/urls.py in the appropriate sections
    path('live-status/<int:doctor_id>/', views.live_status, name='live_status'),
# Patient Feedback URLs
    path('give-feedback/<int:appointment_id>/', views.give_feedback, name='give_feedback'),
    path('my-feedbacks/', views.my_feedbacks, name='my_feedbacks'),
    path('edit-feedback/<int:feedback_id>/', views.edit_feedback, name='edit_feedback'),
    path('delete-feedback/<int:feedback_id>/', views.delete_feedback, name='delete_feedback'),

    # Doctor Feedback URLs
    path('doctor-feedbacks/', views.doctor_feedbacks, name='doctor_feedbacks'),

    # API
    path('api/doctor-rating/<int:doctor_id>/', views.get_doctor_rating, name='get_doctor_rating'),

]