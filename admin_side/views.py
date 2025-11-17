from django.shortcuts import get_object_or_404, render, redirect
from django.contrib import messages
from django.http import JsonResponse
from django.contrib.auth import get_user_model
import csv
from .models import Department, Semester, Course,Faculty,AcademicRequest,Section,Meeting
from .forms import CustomUserCreationForm , CourseForm,FacultyForm,AcademicRequestForm,SectionForm,MeetingForm
from users.decorators import role_required
from django.http import HttpResponse
from .models import Room
from .forms import RoomForm
from AITTGen.timetable_solver import solver
from django.contrib.auth import logout
from admin_side.models import TimetableEntry, Meeting





User = get_user_model()


# ---------------------- Admin Dashboard ----------------------
@role_required(['admin'])
def admin_dashboard(request):
    return render(request, 'admin_dashboard.html')


def logout_view(request):
    if request.method == 'POST':
        logout(request)  # This ends the user session
        return redirect('homepage')  # Redirect to homepage
    else:
        return redirect('admin_side:admin_dashboard')
    

# ---------------------- Student Management ----------------------
@role_required(['admin'])
def student_management(request):
    users = User.objects.filter(role__iexact='Student')
    form = CustomUserCreationForm()

    if request.method == "POST":
        form = CustomUserCreationForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "User added successfully!")
            return redirect('admin_side:student_management')
        messages.error(request, "Please correct the errors below.")

    return render(request, 'admin_student_management.html', {'users': users, 'form': form})


# ---------------------- Faculty Management ----------------------
@role_required(['admin'])
def faculty_management(request):
    users = User.objects.filter(role__iexact='Faculty')
    form = CustomUserCreationForm()

    if request.method == "POST":
        form = CustomUserCreationForm(request.POST)
        if form.is_valid():
            user = form.save(commit=False)
            user.role = 'Faculty'
            user.save()
            messages.success(request, "Faculty added successfully!")
            return redirect('admin_side:faculty_management')
        messages.error(request, "Please correct the errors below.")

    return render(request, 'admin_faculty_management.html', {'users': users, 'form': form})


# ---------------------- Departments ----------------------
@role_required(['admin'])
def manage_departments(request):
    if request.method == 'POST':
        dept_id = request.POST.get('dept_id')
        name = request.POST.get('name')
        if dept_id and name:
            Department.objects.create(dept_id=dept_id, name=name)
            messages.success(request, f"Department {name} added successfully!")
            return redirect('admin_side:manage_departments')

    departments = Department.objects.all()
    return render(request, 'manage_departments.html', {'departments': departments})


@role_required(['admin'])
def view_departments(request):
    departments = Department.objects.all()
    return render(request, 'view_departments.html', {'departments': departments})


@role_required(['admin'])
def delete_department(request, dept_id):
    """
    Deletes a department via AJAX POST request.
    Requires CSRF token in the request headers.
    """
    if request.method == 'POST':
        dept = get_object_or_404(Department, id=dept_id)
        dept.delete()
        return JsonResponse({'success': True})
    return JsonResponse({'success': False, 'error': 'Invalid request'}, status=400)


@role_required(['admin'])
def import_departments(request):
    message = ""
    if request.method == 'POST' and request.FILES.get('csv_file'):
        csv_file = request.FILES['csv_file']
        if not csv_file.name.endswith('.csv'):
            message = "Please upload a CSV file."
        else:
            file_data = csv_file.read().decode('utf-8').splitlines()
            reader = csv.reader(file_data)
            for row in reader:
                if len(row) != 2:
                    continue
                dept_id, name = row
                Department.objects.get_or_create(dept_id=dept_id.strip(), name=name.strip())
            message = "Departments imported successfully."
    return render(request, 'import_departments.html', {'message': message})


# ---------------------- Semesters ----------------------
@role_required(['admin'])
def manage_semesters(request):
    departments = Department.objects.all()
    semesters = Semester.objects.all()

    if request.method == "POST":
        sem_number = request.POST.get('sem_number')
        dept_id = request.POST.get('department_id')

        if sem_number and dept_id:
            try:
                sem_number = int(sem_number)
                department = Department.objects.get(id=dept_id)
                Semester.objects.create(sem_number=sem_number, department=department)
                messages.success(request, f"Semester {sem_number} added successfully!")
            except Exception as e:
                messages.error(request, f"Error adding semester: {e}")
            return redirect('admin_side:manage_semesters')

    return render(request, 'manage_semesters.html', {'departments': departments, 'semesters': semesters})


@role_required(['admin'])
def import_semesters(request):
    message = ""
    if request.method == "POST" and request.FILES.get("csv_file"):
        csv_file = request.FILES["csv_file"]
        if not csv_file.name.endswith(".csv"):
            message = "❌ Please upload a valid CSV file."
        else:
            file_data = csv_file.read().decode("utf-8").splitlines()
            reader = csv.reader(file_data)
            added, skipped = 0, 0
            for row in reader:
                if len(row) != 2:
                    skipped += 1
                    continue
                dept_id, sem_number = row[0].strip(), row[1].strip()
                try:
                    department = Department.objects.get(dept_id=dept_id)
                    Semester.objects.get_or_create(department=department, sem_number=int(sem_number))
                    added += 1
                except Department.DoesNotExist:
                    skipped += 1
            message = f"{added} semesters imported. ⚠ {skipped} skipped."
    return render(request, "import_semesters.html", {"message": message})


# ---------------------- View Courses ----------------------
@role_required(['admin'])
def view_courses(request):
    """
    Display all courses for the admin.
    Optional: filter by department or semester.
    """
    courses = Course.objects.all()

    # Optional filters
    dept_filter = request.GET.get('department')
    sem_filter = request.GET.get('semester')

    if dept_filter:
        courses = courses.filter(department__name=dept_filter)
    if sem_filter:
        courses = courses.filter(semester__sem_number=sem_filter)

    context = {
        'courses': courses,
        'departments': Department.objects.all(),  # for filter dropdown
        'semesters': range(1, 9),                # assuming semesters 1-8
        'title': 'View Courses'
    }
    return render(request, 'view_courses.html', context)


@role_required(['admin'])
def view_semesters(request):
    """
    Display all semesters for the admin.
    Optional: filter by department
    """
    semesters = Semester.objects.all()

    dept_filter = request.GET.get('department')
    if dept_filter:
        semesters = semesters.filter(department__name=dept_filter)

    context = {
        'semesters': semesters,
        'departments': Department.objects.all(),
        'title': 'View Semesters'
    }
    return render(request, 'view_semesters.html', context)



@role_required(['admin'])
def delete_semester(request, sem_id):
    """
    Deletes a semester via AJAX POST request.
    Requires CSRF token in the request headers.
    """
    if request.method == "POST":
        try:
            sem = Semester.objects.get(sem_id=sem_id)
            sem.delete()
            return JsonResponse({'success': True})
        except Semester.DoesNotExist:
            return JsonResponse({'success': False, 'error': 'Semester not found.'}, status=404)
    return JsonResponse({'success': False, 'error': 'Invalid request.'}, status=400)


# ---------------------- Other Admin Pages ----------------------
@role_required(['admin'])
def admin_tasks(request):
    return render(request, 'admin_tasks.html')



@role_required(['admin'])
def manage_courses(request):
    form = CourseForm(request.POST or None)
    courses = Course.objects.all()

    # Filter by department if selected (using ID for reliability)
    department_filter = request.GET.get('department')
    if department_filter:
        courses = courses.filter(department__id=department_filter)

    # Filter by semester if selected (using ID for reliability)
    semester_filter = request.GET.get('semester')
    if semester_filter:
        courses = courses.filter(semester__id=semester_filter)

    if request.method == 'POST':
        if form.is_valid():
            form.save()
            messages.success(request, "Course added successfully!")
            
            # CRITICAL FIX: Added the 'admin_side:' namespace
            return redirect('admin_side:manage_courses')
        else:
            messages.error(request, "Please correct the errors below.")

    context = {
        'title': 'Manage Courses',
        'form': form,
        'courses': courses,
        'departments': Department.objects.all(),  # for filter dropdown
        'semesters': Semester.objects.all(), # Pass semester objects for the dropdown
    }
    return render(request, 'manage_courses.html', context)


@role_required(['admin'])
def import_courses(request):
    if request.method == "POST" and request.FILES.get("csv_file"):
        csv_file = request.FILES["csv_file"]
        if not csv_file.name.endswith(".csv"):
            messages.error(request, "Please upload a CSV file.")
        else:
            file_data = csv_file.read().decode("utf-8").splitlines()
            import csv
            reader = csv.reader(file_data)
            for row in reader:
                if len(row) != 5:  # adjust based on your Course model fields
                    continue
                courseid, name, dept_name, sem_num, credit = row
                dept = Department.objects.get(name=dept_name)
                sem = Semester.objects.get(sem_number=sem_num, department=dept)
                Course.objects.get_or_create(
                    courseid=courseid.strip(),
                    course_name=name.strip(),
                    department=dept,
                    semester=sem,
                    credit=int(credit),
                )
            messages.success(request, "Courses imported successfully.")
            return redirect('admin_side:manage_courses')
    return render(request, "import_courses.html")


@role_required(['admin'])
def manage_faculty(request):
    courses = Course.objects.all()
    faculty_list = Faculty.objects.all()

    if request.method == 'POST':
        faculty_id = request.POST.get('faculty_id')
        name = request.POST.get('name')
        role = request.POST.get('role')
        pref1 = request.POST.get('preference1') or None
        pref2 = request.POST.get('preference2') or None
        pref3 = request.POST.get('preference3') or None

        faculty = Faculty(
            faculty_id=faculty_id,
            name=name,
            role=role,
            preference1=Course.objects.get(id=pref1) if pref1 else None,
            preference2=Course.objects.get(id=pref2) if pref2 else None,
            preference3=Course.objects.get(id=pref3) if pref3 else None,
        )
        faculty.save()
        return redirect('admin_side:manage_faculty')

    return render(request, 'manage_faculty.html', {
        'courses': courses,
        'faculty_list': faculty_list,
    })

@role_required(['admin'])
def view_faculty(request):
    faculties = Faculty.objects.all()  # fetch all faculty records
    return render(request, 'view_faculty.html', {'faculties': faculties})


@role_required(['admin'])
def delete_faculty(request, faculty_id):
    faculty = get_object_or_404(Faculty, id=faculty_id)
    faculty.delete()
    messages.success(request, "Faculty deleted successfully ✅")
    return redirect("admin_side:view_faculty")

@role_required(['admin'])
def import_faculty(request):
    if request.method == "POST":
        # You can add logic to handle CSV/Excel import here
        # For now, just redirect back
        return redirect('admin_side:manage_faculty')
    return render(request, 'import_faculty.html')



@role_required(['admin'])
def special_requests(request):
    # Handle form submission
    if request.method == 'POST':
        form = AcademicRequestForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect('admin_side:special_requests')
    else:
        form = AcademicRequestForm()
    
    # Fetch all academic requests
    requests = AcademicRequest.objects.all()
    return render(request, 'special_requests.html', {'requests': requests, 'form': form})

@role_required(['admin'])
def load_semesters(request):
    dept_id = request.GET.get('department')
    if dept_id:
        semesters = Semester.objects.filter(department_id=dept_id).order_by('sem_number')
    else:
        semesters = Semester.objects.none()
    return render(request, 'semester_dropdown.html', {'semesters': semesters})



@role_required(['admin'])
def load_faculty(request):
    # Fetch all faculty, ordered by name
    faculties = Faculty.objects.all().order_by('name')
    return render(request, 'faculty_dropdown.html', {'faculties': faculties})


@role_required(['admin'])
def view_request(request, request_id):
    academic_request = get_object_or_404(AcademicRequest, pk=request_id)
    return render(request, 'view_request.html', {'request_obj': academic_request})


@role_required(['admin'])
def add_meetings(request):
    if request.method == 'POST':
        form = MeetingForm(request.POST)
        if form.is_valid():
            try:
                form.save()
                messages.success(request, "Meeting saved.")
                return redirect('admin_side:add_meetings')
            except Exception as e:
                messages.error(request, f"Error saving meeting: {e}")
        else:
            messages.error(request, "Please correct the form errors.")
    else:
        form = MeetingForm()

    meetings = Meeting.objects.all().order_by('day', 'slot_start')  # <-- updated

    return render(request, 'add_meetings.html', {'form': form, 'meetings': meetings})




@role_required(['admin'])
def import_meetings(request):
    if request.method == 'POST' and request.FILES.get('file'):
        file = request.FILES['file']
        decoded_file = file.read().decode('utf-8').splitlines()
        reader = csv.DictReader(decoded_file)
        for row in reader:
            try:
                Meeting.objects.create(
                    meeting_id=row['meeting_id'],
                    day=row['day'],
                    slot_start=row['slot_start'],
                    slot_end=row['slot_end'],
                    block_type=row['block_type']
                )
            except Exception as e:
                messages.error(request, f"Error importing row {row}: {e}")
        messages.success(request, "CSV Imported Successfully!")
        return redirect('admin_side:add_meetings')

    return render(request, 'import_meetings.html')



@role_required(['admin'])
def view_meetings(request):
    meetings = Meeting.objects.all().order_by('day', 'slot_start')
    return render(request, 'view_meetings.html', {'meetings': meetings})


@role_required(['admin'])
def delete_meeting(request, meeting_id):
    meeting = get_object_or_404(Meeting, meeting_id=meeting_id)
    try:
        meeting.delete()
        messages.success(request, f"Meeting {meeting_id} deleted successfully.")
    except Exception as e:
        messages.error(request, f"Error deleting meeting: {e}")
    return redirect('admin_side:view_meetings')


@role_required(['admin'])

@role_required(['admin'])
def add_rooms(request):
    courses = Course.objects.all()  # fetch all courses for dropdown

    if request.method == 'POST':
        room_id = request.POST.get('room_id')
        category = request.POST.get('category')
        capacity = request.POST.get('capacity')
        selected_courses = request.POST.getlist('courses')  # list of course IDs

        if Room.objects.filter(room_id=room_id).exists():
            messages.error(request, 'Room with this ID already exists!')
        else:
            room = Room.objects.create(room_id=room_id, category=category, capacity=capacity)
            
            # Assign selected courses to the Room
            if selected_courses:
                room.courses.set(selected_courses)
            
            messages.success(request, 'Room added successfully!')

        return redirect('admin_side:add_rooms')

    return render(request, 'add_rooms.html', {'courses': courses})



@role_required(['admin'])
def view_rooms(request):
    rooms = Room.objects.all()
    return render(request, 'view_rooms.html', {'rooms': rooms})


@role_required(['admin'])
def import_rooms(request):
    if request.method == 'POST' and request.FILES.get('file'):
        csv_file = request.FILES['file']
        if not csv_file.name.endswith('.csv'):
            messages.error(request, 'File is not CSV type')
            return redirect('admin_side:add_rooms')

        decoded_file = csv_file.read().decode('utf-8').splitlines()
        reader = csv.DictReader(decoded_file)

        for row in reader:
            room_id = row.get('room_id')
            category = row.get('category')
            capacity = row.get('capacity')

            if not Room.objects.filter(room_id=room_id).exists():
                Room.objects.create(room_id=room_id, category=category, capacity=capacity)

        messages.success(request, 'Rooms imported successfully!')
        return redirect('admin_side:add_rooms')

    return render(request, 'import_rooms.html')



@role_required(['admin'])
def generate_timetable(request):
    message = ""

    if request.method == "POST":
        # 1. Run solver (same as command)
        data = solver.export_input_data()
        result = solver.build_and_solve(data, max_time_seconds=30)

        # 2. Check if solver succeeded
        if result["status"] != "ok":
            messages.error(request, "❌ Solver failed: " + str(result.get("message")))
            return redirect("admin_side:generate_timetable")

        assignments = result["assignments"]

        # 3. Clear old timetable entries
        TimetableEntry.objects.all().delete()

        # 4. Save new timetable entries
        for a in assignments:
            TimetableEntry.objects.create(
                section = Section.objects.get(section_id=a["section"]),
                course  = Course.objects.get(courseid=a["course"]),
                day = a["day"],
                start_slot = a["start_slot"],
                duration = a["duration"],
                room = Room.objects.get(room_id=a["room"]),
                teacher = Faculty.objects.get(faculty_id=a["teacher"]),
            )

        messages.success(request, "✅ Timetable generated successfully!")
        return redirect("admin_side:view_timetable")  # << open timetable

    return render(request, "generate_timetable.html", {"message": message})



def delete_course(request, course_id):
    # Get the specific course object, or return a 404 error if not found
    course = get_object_or_404(Course, pk=course_id)
    
    if request.method == 'POST':
        # --- THIS IS THE FIX ---
        # Change course.name to course.course_name
        course_name = course.course_name 
        
        course.delete()
        
        # You can now use course_name in your success message
        messages.success(request, f"Course '{course_name}' has been deleted successfully.")
        
        return redirect('admin_side:view_courses')
        
    # If it's not a POST request, just redirect back
    return redirect('admin_side:manage_courses')


# ----------------------Section page views------------------
@role_required(['admin'])
def add_section(request):
    if request.method == 'POST':
        form = SectionForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Section added successfully.")
            return redirect('admin_side:view_sections')
    else:
        form = SectionForm()
    context = {'form': form}
    return render(request, 'add_section.html', context)


@role_required(['admin'])
def section_list(request):
    all_sections = Section.objects.all()
    context = {'sections': all_sections}
    return render(request, 'section_list.html', context)




@role_required(['admin'])
def import_sections(request):
    if request.method == 'POST' and request.FILES.get('file'):
        file = request.FILES['file']
        decoded_file = file.read().decode('utf-8').splitlines()
        reader = csv.DictReader(decoded_file)
        for row in reader:
            try:
                Section.objects.create(
                    section_id=row['section_id'],
                    department_name=row['department_name'],
                    semester=row['semester'],
                    section_number=row['section_number'],
                    section_capacity=row['section_capacity']
                )
            except Exception as e:
                messages.error(request, f"Error importing row {row}: {e}")
        messages.success(request, "CSV Imported Successfully!")
        return redirect('admin_side:add_section')

    return render(request, 'import_sections.html')

@role_required(['admin'])
def view_timetable(request):
    entries = TimetableEntry.objects.all().order_by("section", "day", "start_slot")

    print("\n=== ENTRIES IN DB ===")
    for e in entries:
        print(e.section, e.course, e.day, e.start_slot)

    slots = Meeting.objects.order_by("day", "slot_start")

    slot_labels = []
    seen = set()
    for m in slots:
        label = f"{m.slot_start.strftime('%H:%M')}–{m.slot_end.strftime('%H:%M')}"
        if label not in seen:
            seen.add(label)
            slot_labels.append(label)

    days = ["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday"]

    timetable = {}

    for e in entries:
        time_label = slot_labels[e.start_slot]
        timetable.setdefault(e.section, {})
        timetable[e.section].setdefault(time_label, {})
        timetable[e.section][time_label][e.day] = e


    return render(request, "view_timetable.html", {
        "sections": timetable,
        "days": days,
        "slot_labels": slot_labels,
    })
