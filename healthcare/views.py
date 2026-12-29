from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.models import User
from django.db.models import Q, Count
from datetime import date, datetime, timedelta  # Added timedelta
from .models import Patient, Doctor, Appointment, Department
from django.core.exceptions import ValidationError
from django.utils import timezone  # Add this line

# Home Page
def index(request):
    departments = Department.objects.all()[:4]
    doctors = Doctor.objects.filter(is_available=True)[:3]
    context = {
        'departments': departments,
        'doctors': doctors
    }
    return render(request, 'healthcare/index.html', context)

# User Registration
def register(request):
    if request.method == 'POST':
        # Get form data
        username = request.POST.get('username')
        first_name = request.POST.get('first_name')
        last_name = request.POST.get('last_name')
        email = request.POST.get('email')
        password1 = request.POST.get('password1')
        password2 = request.POST.get('password2')
        phone = request.POST.get('phone')
        address = request.POST.get('address')
        date_of_birth = request.POST.get('date_of_birth')
        blood_group = request.POST.get('blood_group')
        emergency_contact = request.POST.get('emergency_contact')

        # Validation
        if password1 != password2:
            messages.error(request, 'Passwords do not match!')
            return redirect('healthcare:register')

        if User.objects.filter(username=username).exists():
            messages.error(request, 'Username already exists!')
            return redirect('healthcare:register')

        if User.objects.filter(email=email).exists():
            messages.error(request, 'Email already registered!')
            return redirect('healthcare:register')

        try:
            # Create user
            user = User.objects.create_user(
                username=username,
                email=email,
                password=password1,
                first_name=first_name,
                last_name=last_name
            )

            # Create patient profile
            Patient.objects.create(
                user=user,
                phone=phone,
                address=address,
                date_of_birth=date_of_birth,
                blood_group=blood_group,
                emergency_contact=emergency_contact
            )

            messages.success(request, 'Registration successful! Please login.')
            return redirect('healthcare:user_login')
            
        except Exception as e:
            messages.error(request, f'Registration failed: {str(e)}')
            return redirect('healthcare:register')

    return render(request, 'healthcare/register.html')

# User Login
def user_login(request):
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        user = authenticate(request, username=username, password=password)

        if user is not None:
            if hasattr(user, 'patient'):  # Check if user is a patient
                login(request, user)
                messages.success(request, f'Welcome back, {user.first_name}!')
                return redirect('healthcare:user_dashboard')
            else:
                messages.error(request, 'This account is not registered as a patient.')
        else:
            messages.error(request, 'Invalid username or password.')

    return render(request, 'healthcare/user_login.html')

# Admin Login
def admin_login(request):
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        user = authenticate(request, username=username, password=password)

        if user is not None and user.is_staff:  # Check if user is admin/staff
            login(request, user)
            messages.success(request, f'Welcome Admin, {user.first_name}!')
            return redirect('healthcare:admin_dashboard')
        else:
            messages.error(request, 'Invalid admin credentials.')

    return render(request, 'healthcare/admin_login.html')

# Logout
def user_logout(request):
    logout(request)
    messages.success(request, 'You have been logged out successfully.')
    return redirect('healthcare:index')

# Profile View
@login_required
def profile(request):
    try:
        patient = request.user.patient
        today_date = timezone.now().date()
        now_time = timezone.now().time()

        # Fix: Changed '-appointment_time' to 'token_number'
        appointments = Appointment.objects.filter(patient=patient).order_by('-appointment_date', 'token_number')
        
        # Statistics for the stats cards
        stats = appointments.aggregate(
            total=Count('id'),
            pending=Count('id', filter=Q(status='pending')),
            confirmed=Count('id', filter=Q(status='confirmed')),
            completed=Count('id', filter=Q(status='completed'))
        )

        # Apply AI Prediction logic for appointments happening today
        for app in appointments:
            if app.appointment_date == today_date and app.status in ['pending', 'confirmed']:
                # 1. Calculate Queue Position
                people_ahead = Appointment.objects.filter(
                    doctor=app.doctor,
                    appointment_date=today_date,
                    token_number__lt=app.token_number,
                    status__in=['confirmed', 'pending']
                ).count()
                
                app.position = people_ahead + 1
                
                # 2. Estimate Time
                doctor = app.doctor
                wait_per_patient = 10 
                total_wait = app.position * wait_per_patient
                
                # Use Doctor shift times
                start1 = doctor.consul_start1 
                end1 = doctor.consul_end1
                start2 = doctor.consul_start2
                
                # Calculate starting point
                if now_time > start1:
                    calc_base = datetime.combine(today_date, now_time)
                else:
                    calc_base = datetime.combine(today_date, start1)

                estimated_dt = calc_base + timedelta(minutes=total_wait)

                # Jump the break period if necessary
                break_time_dt = datetime.combine(today_date, end1)
                if estimated_dt > break_time_dt:
                    overflow = estimated_dt - break_time_dt
                    estimated_dt = datetime.combine(today_date, start2) + overflow

                app.estimated_time = estimated_dt.time()
                app.wait_minutes = total_wait
            else:
                app.position = None

        context = {
            'patient': patient,
            'appointments': appointments,
            'today': today_date,
            'total_appointments': stats['total'],
            'pending_appointments': stats['pending'],
            'confirmed_appointments': stats['confirmed'],
            'completed_appointments': stats['completed'],
        }
        return render(request, 'healthcare/profile.html', context)
    except Patient.DoesNotExist:
        messages.error(request, 'Patient profile not found.')
        return redirect('healthcare:index')
# Edit Profile
@login_required
def edit_profile(request):
    try:
        patient = request.user.patient
    except Patient.DoesNotExist:
        messages.error(request, 'Patient profile not found.')
        return redirect('healthcare:index')
    
    if request.method == 'POST':
        # Update User model
        user = request.user
        user.first_name = request.POST.get('first_name')
        user.last_name = request.POST.get('last_name')
        user.email = request.POST.get('email')
        user.save()
        
        # Update Patient model
        patient.phone = request.POST.get('phone')
        patient.emergency_contact = request.POST.get('emergency_contact')
        patient.date_of_birth = request.POST.get('date_of_birth')
        patient.blood_group = request.POST.get('blood_group')
        patient.address = request.POST.get('address')
        
        # Optional fields if they exist in your model
        if hasattr(patient, 'height'):
            patient.height = request.POST.get('height')
        if hasattr(patient, 'weight'):
            patient.weight = request.POST.get('weight')
        if hasattr(patient, 'allergies'):
            patient.allergies = request.POST.get('allergies')
        if hasattr(patient, 'medical_conditions'):
            patient.medical_conditions = request.POST.get('medical_conditions')
        
        patient.save()
        
        messages.success(request, 'Profile updated successfully!')
        return redirect('healthcare:profile')
    
    # GET request - display edit form
    context = {
        'patient': patient,
        'user': request.user
    }
    return render(request, 'healthcare/edit_profile.html', context)

# User Dashboard
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models import Q, Count
from django.utils import timezone
from datetime import date, datetime, timedelta # IMPORTED AT THE TOP
from .models import Patient, Appointment, Doctor, Tokens

@login_required
def user_dashboard(request):
    try:
        patient = request.user.patient
        today_date = timezone.now().date()
        
        # 1. Base Query
        appointments = Appointment.objects.filter(patient=patient).order_by('-appointment_date', 'token_number')

        # 2. Statistics Aggregation
        stats = appointments.aggregate(
            total=Count('id'),
            pending=Count('id', filter=Q(status='pending')),
            confirmed=Count('id', filter=Q(status='confirmed')),
            completed=Count('id', filter=Q(status='completed')),
            cancelled=Count('id', filter=Q(status='cancelled'))
        )

        # 3. Get Upcoming Appointments
        upcoming_appointments = appointments.filter(
            status__in=['confirmed', 'pending'],
            appointment_date__gte=today_date
        ).select_related('doctor__user')[:5]

        # 4. AI Queue Prediction Logic
        now = timezone.now()
        current_time = now.time()

        for app in upcoming_appointments:
            if app.appointment_date == today_date:
                # Count people ahead
                people_ahead = Appointment.objects.filter(
                    doctor=app.doctor,
                    appointment_date=today_date,
                    token_number__lt=app.token_number,
                    status__in=['confirmed', 'pending']
                ).count()
                
                app.position = people_ahead + 1
                
                # Estimate Time Logic
                doctor = app.doctor
                wait_per_patient = 10 
                total_wait_needed = app.position * wait_per_patient
                
                # Access doctor shift times
                start1 = doctor.consul_start1 
                end1 = doctor.consul_end1
                start2 = doctor.consul_start2
                
                # Determine starting point for calculation
                calc_start_dt = datetime.combine(today_date, start1)
                if current_time > start1:
                    calc_start_dt = datetime.combine(today_date, current_time)

                # Add waiting time
                estimated_dt = calc_start_dt + timedelta(minutes=total_wait_needed)

                # Break/Shift Logic (jumping the lunch gap)
                break_time_dt = datetime.combine(today_date, end1)
                if estimated_dt > break_time_dt:
                    overflow = estimated_dt - break_time_dt
                    estimated_dt = datetime.combine(today_date, start2) + overflow

                app.estimated_time = estimated_dt.time()
                app.wait_minutes = total_wait_needed
            else:
                app.position = None
                app.estimated_time = None

        context = {
            'patient': patient,
            'today': today_date,
            'total_appointments': stats['total'],
            'pending_appointments': stats['pending'],
            'confirmed_appointments': stats['confirmed'],
            'completed_appointments': stats['completed'],
            'cancelled_appointments': stats['cancelled'],
            'upcoming_appointments': upcoming_appointments,
        }
        return render(request, 'healthcare/user_dashboard.html', context)
        
    except Patient.DoesNotExist:
        messages.error(request, 'Patient profile not found.')
        return redirect('healthcare:index')
    
from django.shortcuts import render, get_object_or_404
from .models import Doctor, Appointment
from django.utils import timezone

def live_status(request, doctor_id):
    doctor = get_object_or_404(Doctor, id=doctor_id)
    today = timezone.now().date()
    
    # Get all active appointments for today ordered by token
    queue = Appointment.objects.filter(
        doctor=doctor,
        appointment_date=today,
        status__in=['pending', 'confirmed', 'serving'] # Include serving status if used
    ).order_by('token_number')
    
    # Identify who is currently being served
    current_serving = queue.filter(is_serving=True).first()
    
    context = {
        'doctor': doctor,
        'queue': queue,
        'current_serving': current_serving,
        'today': today,
    }
    return render(request, 'healthcare/live_status.html', context)
@staff_member_required
def admin_dashboard(request):
    # Statistics
    total_patients = Patient.objects.count()
    total_doctors = Doctor.objects.count()
    total_appointments = Appointment.objects.count()
    pending_appointments = Appointment.objects.filter(status='pending').count()
    confirmed_appointments = Appointment.objects.filter(status='confirmed').count()
    completed_appointments = Appointment.objects.filter(status='completed').count()
    cancelled_appointments = Appointment.objects.filter(status='cancelled').count()

    # Recent appointments
    recent_appointments = Appointment.objects.all().order_by('-created_at')[:10]

    # Appointments today
    appointments_today = Appointment.objects.filter(appointment_date=date.today()).count()

    context = {
        'total_patients': total_patients,
        'total_doctors': total_doctors,
        'total_appointments': total_appointments,
        'pending_appointments': pending_appointments,
        'confirmed_appointments': confirmed_appointments,
        'completed_appointments': completed_appointments,
        'cancelled_appointments': cancelled_appointments,
        'appointments_today': appointments_today,
        'recent_appointments': recent_appointments,
    }
    return render(request, 'healthcare/admin_dashboard.html', context)


# Book Appointment
import google.generativeai as genai
from django.conf import settings
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from datetime import datetime, date
from .models import Patient, Doctor, Appointment, Tokens

# Configure Gemini AI
genai.configure(api_key=settings.GOOGLE_API_KEY)
ai_model = genai.GenerativeModel('gemini-2.5-flash')

@login_required
def book_appointment(request):
    try:
        patient = request.user.patient
    except Patient.DoesNotExist:
        messages.error(request, 'Please complete your patient profile first.')
        return redirect('healthcare:user_dashboard')

    if request.method == 'POST':
        doctor_id = request.POST.get('doctor')
        appointment_date_str = request.POST.get('appointment_date')
        symptoms = request.POST.get('symptoms')

        # 1. Basic Validation
        if not all([doctor_id, appointment_date_str, symptoms]):
            messages.error(request, 'All fields are required!')
            return redirect('healthcare:book_appointment')

        # 2. Date Validation
        try:
            appointment_date = datetime.strptime(appointment_date_str, '%Y-%m-%d').date()
            if appointment_date < date.today():
                messages.error(request, 'Appointment date cannot be in the past!')
                return redirect('healthcare:book_appointment')
        except ValueError:
            messages.error(request, 'Invalid date format!')
            return redirect('healthcare:book_appointment')

        doctor = get_object_or_404(Doctor, id=doctor_id)

        # 3. AI Priority Assessment via Gemini
        try:
            prompt = f"""
            You are a medical triage assistant. Analyze these symptoms: "{symptoms}"
            Categorize the priority as exactly one of these words: 'emergency', 'urgent', or 'regular'.
            - 'emergency': Life-threatening, severe chest pain, heavy bleeding, difficulty breathing.
            - 'urgent': High fever, possible fractures, severe pain but stable.
            - 'regular': Routine checkups, cold/flu, minor aches, follow-ups.
            Return ONLY the word in lowercase.
            """
            response = ai_model.generate_content(prompt)
            priority = response.text.strip().lower()
            
            # Validation for AI response
            if priority not in ['emergency', 'urgent', 'regular']:
                priority = 'regular'
        except Exception as e:
            # Fallback to regular if AI service is down
            priority = 'regular'

        # 4. Availability & Business Logic
        day_name = appointment_date.strftime('%A')
        if day_name not in doctor.available_days:
            messages.error(request, f'Dr. {doctor.user.last_name} is not available on {day_name}s')
            return redirect('healthcare:book_appointment')

        # Check Daily Limit
        daily_count = Appointment.objects.filter(
            doctor=doctor,
            appointment_date=appointment_date,
            status__in=['confirmed', 'pending']
        ).count()
        
        if daily_count >= doctor.max_appointments_per_day:
            messages.error(request, f'Doctor has reached the maximum limit for this day.')
            return redirect('healthcare:book_appointment')

        # Prevent Double Booking same doctor/same day
        if Appointment.objects.filter(patient=patient, doctor=doctor, 
                                    appointment_date=appointment_date, 
                                    status__in=['confirmed', 'pending']).exists():
            messages.error(request, f'You already have an appointment with this doctor on this date.')
            return redirect('healthcare:book_appointment')

        # 5. Create Appointment
        try:
            # The signal (post_save) will automatically:
            # - Create a record in the Tokens model
            # - Re-calculate all token numbers for the day based on priority
            appointment = Appointment.objects.create(
                patient=patient,
                doctor=doctor,
                appointment_date=appointment_date,
                symptoms=symptoms,
                priority=priority,
                status='confirmed'
            )

            # Refresh to get the token_number assigned by the Tokens logic
            appointment.refresh_from_db()

            priority_icons = {
                'emergency': '🚨 EMERGENCY',
                'urgent': '⚠️ URGENT',
                'regular': '✅ REGULAR'
            }
            
            messages.success(
                request, 
                f"{priority_icons.get(priority)} priority assigned. Your Token Number is {appointment.token_number}."
            )
            
        except Exception as e:
            messages.error(request, f'Error booking appointment: {str(e)}')
            
        return redirect('healthcare:my_appointments')

    # GET Request logic
    doctors = Doctor.objects.filter(is_available=True)
    return render(request, 'healthcare/book_appointment.html', {
        'doctors': doctors,
        'today': date.today(),
    })

# My Appointments
@login_required
def my_appointments(request):
    try:
        patient = request.user.patient
        appointments = Appointment.objects.filter(patient=patient).order_by('-appointment_date', '-token_number')
        
        # Filter by status
        status_filter = request.GET.get('status', 'all')
        if status_filter != 'all':
            appointments = appointments.filter(status=status_filter)
        
        # Filter by priority
        priority_filter = request.GET.get('priority', 'all')
        if priority_filter != 'all':
            appointments = appointments.filter(priority=priority_filter)
        
        # Search by doctor name
        search_query = request.GET.get('search', '')
        if search_query:
            appointments = appointments.filter(
                Q(doctor__user__first_name__icontains=search_query) |
                Q(doctor__user__last_name__icontains=search_query)
            )
        
        context = {
            'appointments': appointments,
            'current_filter': status_filter,
            'priority_filter': priority_filter,
            'search_query': search_query
        }
        return render(request, 'healthcare/my_appointments.html', context)
    except Patient.DoesNotExist:
        messages.error(request, 'Patient profile not found.')
        return redirect('healthcare:index')

# Cancel Appointment
@login_required
def cancel_appointment(request, appointment_id):
    try:
        appointment = get_object_or_404(Appointment, id=appointment_id, patient=request.user.patient)

        if appointment.status == 'cancelled':
            messages.warning(request, 'This appointment is already cancelled.')
        elif appointment.status == 'completed':
            messages.error(request, 'Completed appointments cannot be cancelled.')
        else:
            appointment.status = 'cancelled'
            appointment.save()
            messages.success(request, 'Appointment cancelled successfully.')
            
    except Patient.DoesNotExist:
        messages.error(request, 'Patient profile not found.')
    except Exception as e:
        messages.error(request, f'Error cancelling appointment: {str(e)}')
    
    return redirect('healthcare:my_appointments')

# Admin - Manage Appointments
@staff_member_required
def manage_appointments(request):
    appointments = Appointment.objects.all().order_by('status', '-appointment_date')

    # Filter by status
    status_filter = request.GET.get('status', 'all')
    if status_filter != 'all':
        appointments = appointments.filter(status=status_filter)

    context = {
        'appointments': appointments,
        'current_filter': status_filter
    }
    return render(request, 'healthcare/manage_appointments.html', context)

# Admin - Assign Time Slot
@staff_member_required
def assign_time_slot(request, appointment_id):
    appointment = get_object_or_404(Appointment, id=appointment_id)

    if request.method == 'POST':
        slot_number = request.POST.get('slot_number')
        appointment_time = request.POST.get('appointment_time')
        notes = request.POST.get('notes')

        # Validation
        if not slot_number or not appointment_time:
            messages.error(request, 'Slot number and time are required!')
            return redirect('healthcare:assign_time_slot', appointment_id=appointment_id)

        # Check for duplicate slot for same doctor and date
        try:
            slot_int = int(slot_number)
        except (ValueError, TypeError):
            messages.error(request, 'Invalid slot number.')
            return redirect('healthcare:assign_time_slot', appointment_id=appointment_id)

        conflict_qs = Appointment.objects.filter(
            doctor=appointment.doctor,
            appointment_date=appointment.appointment_date,
            slot_number=slot_int
        ).exclude(pk=appointment.pk)

        if conflict_qs.exists():
            # compute next available slot for this doctor and date
            doctor = appointment.doctor
            used = set(Appointment.objects.filter(doctor=doctor, appointment_date=appointment.appointment_date).exclude(pk=appointment.pk).values_list('slot_number', flat=True))
            next_slot = None
            for s in range(1, (doctor.max_appointments_per_day or 20) + 1):
                if s not in used:
                    next_slot = s
                    break

            # Render non-approval page listing conflicts
            context = {
                'conflicts': conflict_qs,
                'slot_number': slot_number,
                'appointment_date': appointment.appointment_date,
                'next_slot': next_slot,
            }
            return render(request, 'healthcare/admin_non_approval.html', context)

        # Update appointment
        appointment.slot_number = slot_int
        try:
            appointment.appointment_time = datetime.strptime(appointment_time, '%H:%M').time()
        except ValueError:
            messages.error(request, 'Invalid time format!')
            return redirect('healthcare:assign_time_slot', appointment_id=appointment_id)

        appointment.notes = notes
        appointment.status = 'confirmed'

        try:
            appointment.save()
        except ValidationError as e:
            # If model validation fails, show non-approval page with errors
            context = {
                'errors': e.messages,
                'conflicts': Appointment.objects.filter(
                    doctor=appointment.doctor,
                    appointment_date=appointment.appointment_date,
                    slot_number=slot_number
                ).exclude(pk=appointment.pk),
                'slot_number': slot_number,
                'appointment_date': appointment.appointment_date,
                'next_slot': next_slot,
            }
            return render(request, 'healthcare/admin_non_approval.html', context)

        messages.success(request, f'Time slot assigned successfully to {appointment.patient.user.get_full_name()}')
        return redirect('healthcare:manage_appointments')

    context = {
        'appointment': appointment
    }
    return render(request, 'healthcare/assign_time_slot.html', context)

# Admin - View All Patients
@staff_member_required
def manage_patients(request):
    patients = Patient.objects.all().select_related('user')
    context = {
        'patients': patients
    }
    return render(request, 'healthcare/manage_patients.html', context)

# Admin - View All Doctors
@staff_member_required
def manage_doctors(request):
    doctors = Doctor.objects.all().select_related('user', 'department')
    context = {
        'doctors': doctors
    }
    return render(request, 'healthcare/manage_doctors.html', context)


# // manage_doctors//
# Doctor Login
def doctor_login(request):
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        user = authenticate(request, username=username, password=password)

        if user is not None:
            try:
                doctor = Doctor.objects.get(user=user)
                login(request, user)
                messages.success(request, f'Welcome Dr. {user.get_full_name()}!')
                return redirect('healthcare:doctor_dashboard')
            except Doctor.DoesNotExist:
                messages.error(request, 'This account is not registered as a doctor.')
        else:
            messages.error(request, 'Invalid username or password.')

    return render(request, 'healthcare/doctor_login.html')

# Doctor Dashboard
from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models import Count, Q
from datetime import date, timedelta
from .models import Doctor, Appointment, Tokens

@login_required
def doctor_dashboard(request):
    try:
        # 1. Authorization & Profile Fetch
        doctor = request.user.doctor
        today = date.today()
        
        # 2. Get Today's Queue (Sorted by Token Number)
        # We use select_related to reduce database hits for patient/user info
        today_appointments = Appointment.objects.filter(
            doctor=doctor,
            appointment_date=today,
            status__in=['confirmed', 'pending']
        ).select_related('patient__user').order_by('token_number')
        
        # 3. Get Currently Serving Patient
        current_serving = today_appointments.filter(is_serving=True).first()
        
        # 4. Upcoming appointments (Next 7 days, excluding today)
        upcoming_appointments = Appointment.objects.filter(
            doctor=doctor,
            appointment_date__gt=today,
            appointment_date__lte=today + timedelta(days=7),
            status__in=['confirmed', 'pending']
        ).select_related('patient__user').order_by('appointment_date', 'token_number')[:10]
        
        # 5. Statistics Calculation
        # Aggregate stats in one or two queries for efficiency
        stats = Appointment.objects.filter(doctor=doctor, appointment_date=today).aggregate(
            total=Count('id'),
            completed=Count('id', filter=Q(status='completed')),
            pending=Count('id', filter=Q(status='pending')),
            confirmed=Count('id', filter=Q(status='confirmed')),
            emergencies=Count('id', filter=Q(priority='emergency', status__in=['confirmed', 'pending']))
        )
        
        # Weekly statistics
        week_end = today + timedelta(days=7)
        total_week_count = Appointment.objects.filter(
            doctor=doctor,
            appointment_date__range=[today, week_end],
            status__in=['confirmed', 'pending', 'completed']
        ).count()
        
        # Total unique patients treated by this doctor
        total_patients_count = Appointment.objects.filter(
            doctor=doctor
        ).values('patient').distinct().count()
        
        context = {
            'doctor': doctor,
            'today_appointments': today_appointments,
            'current_serving': current_serving,
            'upcoming_appointments': upcoming_appointments,
            
            # Stats
            'total_appointments_today': stats['total'],
            'completed_today': stats['completed'],
            'pending_today': stats['pending'],
            'confirmed_today': stats['confirmed'],
            'emergency_count': stats['emergencies'],
            'week_appointments': total_week_count,
            'total_patients': total_patients_count,
            
            'today': today,
        }
        
        return render(request, 'healthcare/doctor_dashboard.html', context)
        
    except Doctor.DoesNotExist:
        messages.error(request, 'Doctor profile not found.')
        return redirect('healthcare:doctor_login')
    except AttributeError:
        messages.error(request, 'You are not authorized to access this page.')
        return redirect('healthcare:doctor_login')
# Doctor - View All Appointments
from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from .models import Doctor, Appointment

@login_required
def doctor_appointments(request):
    try:
        doctor = request.user.doctor
        
        # Get filter parameters from the URL
        status_filter = request.GET.get('status', 'all')
        date_filter = request.GET.get('date', '')
        priority_filter = request.GET.get('priority', 'all') # Added priority filter
        
        # Base queryset: Primary sort by Date (newest first), 
        # Secondary sort by Token (1, 2, 3...)
        appointments = Appointment.objects.filter(doctor=doctor).select_related('patient__user').order_by('-appointment_date', 'token_number')
        
        # Apply Status Filter
        if status_filter != 'all':
            appointments = appointments.filter(status=status_filter)
        
        # Apply Date Filter
        if date_filter:
            appointments = appointments.filter(appointment_date=date_filter)
            
        # Apply Priority Filter (New)
        if priority_filter != 'all':
            appointments = appointments.filter(priority=priority_filter)
        
        # Get unique dates for the dropdown filter
        # We only show dates where appointments actually exist for this doctor
        unique_dates = Appointment.objects.filter(doctor=doctor).dates('appointment_date', 'day', order='DESC')
        
        context = {
            'appointments': appointments,
            'current_status': status_filter,
            'current_date': date_filter,
            'current_priority': priority_filter,
            'unique_dates': unique_dates,
            'doctor': doctor,
        }
        return render(request, 'healthcare/doctor_appointments.html', context)
        
    except Doctor.DoesNotExist:
        messages.error(request, 'Doctor profile not found.')
        return redirect('healthcare:doctor_login')
    except AttributeError:
        messages.error(request, 'Unauthorized access.')
        return redirect('healthcare:doctor_login')# Doctor - Update Appointment Status
@login_required
def doctor_update_appointment(request, appointment_id):
    try:
        doctor = request.user.doctor
        appointment = get_object_or_404(Appointment, id=appointment_id, doctor=doctor)
        
        if request.method == 'POST':
            new_status = request.POST.get('status')
            notes = request.POST.get('notes')
            
            if new_status in ['confirmed', 'completed', 'cancelled']:
                appointment.status = new_status
                if notes:
                    appointment.notes = notes
                appointment.save()
                messages.success(request, f'Appointment status updated to {new_status}.')
            else:
                messages.error(request, 'Invalid status.')
            
        return redirect('healthcare:doctor_appointments')
        
    except Doctor.DoesNotExist:
        messages.error(request, 'Doctor profile not found.')
        return redirect('healthcare:doctor_login')


@login_required
def doctor_patient_detail(request, patient_id):
    try:
        doctor = request.user.doctor
        patient = get_object_or_404(Patient, id=patient_id)
        
        # Get patient's appointments with this doctor
        appointments = Appointment.objects.filter(
            doctor=doctor,
            patient=patient
        ).order_by('-appointment_date')
        
        context = {
            'patient': patient,
            'appointments': appointments,
            'doctor': doctor,
        }
        return render(request, 'healthcare/doctor_patient_detail.html', context)
        
    except Doctor.DoesNotExist:
        messages.error(request, 'Doctor profile not found.')
        return redirect('healthcare:doctor_login')

@login_required
def doctor_live_queue(request):
    try:
        doctor = request.user.doctor
        today = date.today()
        
        # Get today's appointments in order
        today_appointments = Appointment.objects.filter(
            doctor=doctor,
            appointment_date=today,
            status__in=['confirmed', 'pending', 'completed']
        ).order_by('token_number')
        
        # Current serving patient
        current_patient = today_appointments.filter(
            is_serving=True,
            status='confirmed'
        ).first()
        
        # Next 5 patients
        next_patients = today_appointments.filter(
            is_serving=False,
            status='confirmed'
        ).order_by('token_number')[:5]
        
        # Completed patients
        completed_patients = today_appointments.filter(
            status='completed'
        ).order_by('-completed_at')[:5]
        
        context = {
            'doctor': doctor,
            'current_patient': current_patient,
            'next_patients': next_patients,
            'completed_patients': completed_patients,
            'total_waiting': today_appointments.filter(status='confirmed').count(),
            'today': today,
        }
        return render(request, 'healthcare/doctor_live_queue.html', context)
        
    except Doctor.DoesNotExist:
        messages.error(request, 'Doctor profile not found.')
        return redirect('healthcare:doctor_login')
from django.utils import timezone
from django.shortcuts import get_object_or_404, redirect
from django.contrib import messages
from .models import Appointment

@login_required
def start_serving(request, appointment_id):
    try:
        doctor = request.user.doctor
        appointment = get_object_or_404(Appointment, id=appointment_id, doctor=doctor)
        
        # 1. Safety Check: If patient is already completed or cancelled, don't serve
        if appointment.status in ['completed', 'cancelled']:
            messages.error(request, "Cannot serve an appointment that is already finished.")
            return redirect('healthcare:doctor_dashboard')

        # 2. Concurrency Check: Clear any other patient this doctor might be serving
        # This prevents having two patients "Active" at the same time
        Appointment.objects.filter(
            doctor=doctor,
            is_serving=True
        ).update(is_serving=False)
        
        # 3. Start the Session
        appointment.is_serving = True
        appointment.status = 'confirmed' # Ensure it's not 'pending' anymore
        appointment.served_at = timezone.now()
        appointment.save(update_fields=['is_serving', 'status', 'served_at'])
        
        messages.success(request, f'🔔 Now serving: Token #{appointment.token_number} ({appointment.patient.user.get_full_name()})')
        return redirect('healthcare:doctor_dashboard')
        
    except Exception as e:
        messages.error(request, f'Error: {str(e)}')
        return redirect('healthcare:doctor_dashboard')

from django.core.mail import send_mail
from django.conf import settings

@login_required
def complete_serving(request, appointment_id):
    try:
        doctor = request.user.doctor
        appointment = get_object_or_404(Appointment, id=appointment_id, doctor=doctor)
        
        # 1. Update status and timestamps for the CURRENT patient
        appointment.is_serving = False
        appointment.status = 'completed'
        appointment.completed_at = timezone.now()
        
        notes = request.POST.get('doctor_notes')
        if notes:
            appointment.notes = notes
            
        appointment.save()
        messages.success(request, f'✅ Token #{appointment.token_number} session closed.')
        
        # 2. Find the NEXT patient in line
        next_patient_app = Appointment.objects.filter(
            doctor=doctor,
            appointment_date=date.today(),
            status__in=['confirmed', 'pending']
        ).order_by('token_number').first()
        
        if next_patient_app:
            # 3. Send Email to the Next Patient
            patient_user = next_patient_app.patient.user
            subject = f"🔔 You're Next! - Orthoc Healthcare Token #{next_patient_app.token_number}"
            message = f"""
Dear {patient_user.get_full_name()},

The doctor has finished with the previous patient. You are now next in line!

🏥 Doctor: Dr. {doctor.user.last_name}
🔢 Token Number: #{next_patient_app.token_number}
📍 Action: Please proceed to the consultation room or waiting area immediately.

Thank you for your patience.
Orthoc Healthcare Team
            """
            
            try:
                send_mail(
                    subject,
                    message,
                    settings.DEFAULT_FROM_EMAIL,
                    [patient_user.email],
                    fail_silently=False,
                )
                messages.info(request, f"📧 Email alert sent to Token #{next_patient_app.token_number}")
            except Exception as mail_error:
                # Log the error but don't stop the doctor's dashboard from loading
                print(f"Mail failed: {mail_error}")
                messages.warning(request, "Consultation closed, but email notification failed.")

        return redirect('healthcare:doctor_dashboard')
        
    except Exception as e:
        messages.error(request, f'Error: {str(e)}')
        return redirect('healthcare:doctor_dashboard')
@login_required
def public_queue(request, doctor_id):
    doctor = get_object_or_404(Doctor, id=doctor_id)
    today = date.today()
    
    current = Appointment.objects.filter(
        doctor=doctor,
        appointment_date=today,
        is_serving=True
    ).first()
    
    next_five = Appointment.objects.filter(
        doctor=doctor,
        appointment_date=today,
        status='confirmed',
        is_serving=False
    ).order_by('token_number')[:5]
    
    return render(request, 'healthcare/public_queue.html', {
        'doctor': doctor,
        'current': current,
        'next_five': next_five
    })

# Doctor Profile
@login_required
def doctor_profile(request):
    try:
        doctor = request.user.doctor
        
        # Get statistics
        total_patients = Appointment.objects.filter(
            doctor=doctor
        ).values('patient').distinct().count()
        
        total_appointments = Appointment.objects.filter(
            doctor=doctor
        ).count()
        
        experience_years = doctor.experience
        
        context = {
            'doctor': doctor,
            'total_patients': total_patients,
            'total_appointments': total_appointments,
            'experience_years': experience_years,
        }
        return render(request, 'healthcare/doctor_profile.html', context)
        
    except Doctor.DoesNotExist:
        messages.error(request, 'Doctor profile not found.')
        return redirect('healthcare:doctor_login')

# Doctor Edit Profile

from django.contrib import messages
from .models import Doctor
@login_required
def doctor_edit_profile(request):
    try:
        doctor = request.user.doctor
        
        if request.method == 'POST':
            # Update User model
            user = request.user
            user.first_name = request.POST.get('first_name')
            user.last_name = request.POST.get('last_name')
            user.email = request.POST.get('email')
            user.save()
            
            # Helper to handle empty time fields
            def get_time(field_name):
                val = request.POST.get(field_name)
                return val if val else None

            # Update Doctor model
            doctor.qualification = request.POST.get('qualification')
            doctor.experience = request.POST.get('experience')
            doctor.consultation_fee = request.POST.get('consultation_fee')
            doctor.max_appointments_per_day = request.POST.get('max_appointments_per_day')
            doctor.available_days = request.POST.get('available_days')
            doctor.is_available = 'is_available' in request.POST
            
            # Professional Consultation Times
            doctor.consul_start1 = get_time('consul_start1')
            doctor.consul_end1 = get_time('consul_end1')
            doctor.consul_start2 = get_time('consul_start2')
            doctor.consul_end2 = get_time('consul_end2')
            
            doctor.save()
            
            messages.success(request, 'Professional profile updated successfully!')
            return redirect('healthcare:doctor_profile')
        
        return render(request, 'healthcare/doctor_edit_profile.html', {'doctor': doctor})
        
    except Doctor.DoesNotExist:
        messages.error(request, 'Doctor profile not found.')
        return redirect('healthcare:index')
    try:
        doctor = request.user.doctor
        
        if request.method == 'POST':
            # Update User model
            user = request.user
            user.first_name = request.POST.get('first_name')
            user.last_name = request.POST.get('last_name')
            user.email = request.POST.get('email')
            user.save()
            
            # Update Doctor model
            doctor.qualification = request.POST.get('qualification')
            doctor.experience = request.POST.get('experience')
            doctor.consultation_fee = request.POST.get('consultation_fee')
            doctor.max_appointments_per_day = request.POST.get('max_appointments_per_day')
            doctor.available_days = request.POST.get('available_days')
            doctor.is_available = request.POST.get('is_available') == 'on'
            doctor.consul_start1 = request.POST.get('consul_start1')
            doctor.consul_end1 = request.POST.get('consul_end1')
            doctor.consul_start2 = request.POST.get('consul_start2')
            doctor.consul_end2 = request.POST.get('consul_end2')
            doctor.save()
            
            messages.success(request, 'Profile updated successfully!')
            return redirect('healthcare:doctor_profile')
        
        context = {
            'doctor': doctor,
        }
        return render(request, 'healthcare/doctor_edit_profile.html', context)
        
    except Doctor.DoesNotExist:
        messages.error(request, 'Doctor profile not found.')
        return redirect('healthcare:doctor_login')
    
    # Doctor - My Patients


@login_required
def doctor_patients(request):
    try:
        doctor = request.user.doctor
        
        # Get all patients who have appointments with this doctor
        patient_ids = Appointment.objects.filter(
            doctor=doctor
        ).values_list('patient_id', flat=True).distinct()
        
        patients = Patient.objects.filter(id__in=patient_ids).select_related('user')
        
        # Get appointment counts for each patient
        patient_data = []
        for patient in patients:
            appointment_count = Appointment.objects.filter(
                doctor=doctor,
                patient=patient
            ).count()
            
            last_appointment = Appointment.objects.filter(
                doctor=doctor,
                patient=patient
            ).order_by('-appointment_date').first()
            
            patient_data.append({
                'patient': patient,
                'appointment_count': appointment_count,
                'last_appointment': last_appointment,
            })
        
        context = {
            'doctor': doctor,
            'patient_data': patient_data,
        }
        return render(request, 'healthcare/doctor_patients.html', context)
        
    except Doctor.DoesNotExist:
        messages.error(request, 'Doctor profile not found.')
        return redirect('healthcare:doctor_login')
    except Exception as e:
        messages.error(request, f'Error: {str(e)}')
        return redirect('healthcare:doctor_dashboard')
    

    # Add these imports at the top if not already present
from django.http import JsonResponse
from .models import Feedback
from django.db.models import Avg, Count

# Patient - Give Feedback
@login_required
def give_feedback(request, appointment_id):
    try:
        patient = request.user.patient
        appointment = get_object_or_404(Appointment, id=appointment_id, patient=patient, status='completed')
        
        # Check if feedback already exists
        if Feedback.objects.filter(appointment=appointment).exists():
            messages.warning(request, 'You have already given feedback for this appointment.')
            return redirect('healthcare:my_appointments')
        
        if request.method == 'POST':
            rating = request.POST.get('rating')
            comment = request.POST.get('comment')
            is_anonymous = request.POST.get('is_anonymous') == 'on'
            
            if not rating or not comment:
                messages.error(request, 'Please provide both rating and comment.')
                return redirect('healthcare:give_feedback', appointment_id=appointment_id)
            
            try:
                rating = int(rating)
                if rating < 1 or rating > 5:
                    messages.error(request, 'Rating must be between 1 and 5.')
                    return redirect('healthcare:give_feedback', appointment_id=appointment_id)
            except ValueError:
                messages.error(request, 'Invalid rating value.')
                return redirect('healthcare:give_feedback', appointment_id=appointment_id)
            
            # Create feedback
            feedback = Feedback.objects.create(
                patient=patient,
                doctor=appointment.doctor,
                appointment=appointment,
                rating=rating,
                comment=comment,
                is_anonymous=is_anonymous
            )
            
            messages.success(request, 'Thank you for your feedback!')
            return redirect('healthcare:my_appointments')
        
        context = {
            'appointment': appointment,
        }
        return render(request, 'healthcare/give_feedback.html', context)
        
    except Patient.DoesNotExist:
        messages.error(request, 'Patient profile not found.')
        return redirect('healthcare:index')
    except Appointment.DoesNotExist:
        messages.error(request, 'Appointment not found or not completed.')
        return redirect('healthcare:my_appointments')

# Patient - View My Feedbacks
@login_required
def my_feedbacks(request):
    try:
        patient = request.user.patient
        feedbacks = Feedback.objects.filter(patient=patient).select_related('doctor', 'doctor__user', 'appointment').order_by('-created_at')
        
        context = {
            'feedbacks': feedbacks,
        }
        return render(request, 'healthcare/my_feedbacks.html', context)
        
    except Patient.DoesNotExist:
        messages.error(request, 'Patient profile not found.')
        return redirect('healthcare:index')

# Patient - Edit Feedback
@login_required
def edit_feedback(request, feedback_id):
    try:
        patient = request.user.patient
        feedback = get_object_or_404(Feedback, id=feedback_id, patient=patient)
        
        if request.method == 'POST':
            rating = request.POST.get('rating')
            comment = request.POST.get('comment')
            is_anonymous = request.POST.get('is_anonymous') == 'on'
            
            if not rating or not comment:
                messages.error(request, 'Please provide both rating and comment.')
                return redirect('healthcare:edit_feedback', feedback_id=feedback_id)
            
            try:
                rating = int(rating)
                if rating < 1 or rating > 5:
                    messages.error(request, 'Rating must be between 1 and 5.')
                    return redirect('healthcare:edit_feedback', feedback_id=feedback_id)
            except ValueError:
                messages.error(request, 'Invalid rating value.')
                return redirect('healthcare:edit_feedback', feedback_id=feedback_id)
            
            feedback.rating = rating
            feedback.comment = comment
            feedback.is_anonymous = is_anonymous
            feedback.save()
            
            messages.success(request, 'Feedback updated successfully!')
            return redirect('healthcare:my_feedbacks')
        
        context = {
            'feedback': feedback,
        }
        return render(request, 'healthcare/edit_feedback.html', context)
        
    except Patient.DoesNotExist:
        messages.error(request, 'Patient profile not found.')
        return redirect('healthcare:index')

# Patient - Delete Feedback
@login_required
def delete_feedback(request, feedback_id):
    try:
        patient = request.user.patient
        feedback = get_object_or_404(Feedback, id=feedback_id, patient=patient)
        
        if request.method == 'POST':
            feedback.delete()
            messages.success(request, 'Feedback deleted successfully.')
            return redirect('healthcare:my_feedbacks')
        
        context = {
            'feedback': feedback,
        }
        return render(request, 'healthcare/delete_feedback.html', context)
        
    except Patient.DoesNotExist:
        messages.error(request, 'Patient profile not found.')
        return redirect('healthcare:index')

# Doctor - View Feedbacks
@login_required
def doctor_feedbacks(request):
    try:
        doctor = request.user.doctor
        
        # Get all feedbacks for this doctor
        feedbacks = Feedback.objects.filter(doctor=doctor).select_related('patient', 'patient__user', 'appointment').order_by('-created_at')
        
        # Calculate statistics
        total_feedbacks = feedbacks.count()
        avg_rating = feedbacks.aggregate(Avg('rating'))['rating__avg'] or 0
        rating_distribution = {
            5: feedbacks.filter(rating=5).count(),
            4: feedbacks.filter(rating=4).count(),
            3: feedbacks.filter(rating=3).count(),
            2: feedbacks.filter(rating=2).count(),
            1: feedbacks.filter(rating=1).count(),
        }
        
        # Recent feedbacks (last 30 days)
        thirty_days_ago = timezone.now() - timedelta(days=30)
        recent_feedbacks = feedbacks.filter(created_at__gte=thirty_days_ago).count()
        
        context = {
            'feedbacks': feedbacks,
            'total_feedbacks': total_feedbacks,
            'avg_rating': round(avg_rating, 1),
            'rating_distribution': rating_distribution,
            'recent_feedbacks': recent_feedbacks,
        }
        return render(request, 'healthcare/doctor_feedbacks.html', context)
        
    except Doctor.DoesNotExist:
        messages.error(request, 'Doctor profile not found.')
        return redirect('healthcare:doctor_login')

# API endpoint to get doctor rating (for AJAX)
def get_doctor_rating(request, doctor_id):
    try:
        doctor = get_object_or_404(Doctor, id=doctor_id)
        feedbacks = Feedback.objects.filter(doctor=doctor)
        total = feedbacks.count()
        avg_rating = feedbacks.aggregate(Avg('rating'))['rating__avg'] or 0
        
        data = {
            'total_feedbacks': total,
            'avg_rating': round(avg_rating, 1),
            'rating_distribution': {
                5: feedbacks.filter(rating=5).count(),
                4: feedbacks.filter(rating=4).count(),
                3: feedbacks.filter(rating=3).count(),
                2: feedbacks.filter(rating=2).count(),
                1: feedbacks.filter(rating=1).count(),
            }
        }
        return JsonResponse(data)
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=400)