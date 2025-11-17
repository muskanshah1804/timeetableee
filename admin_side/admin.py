from django.contrib import admin
from .models import Department, Semester, AcademicRequest,Meeting
from .forms import RoomForm
from .models import Course,Faculty,Room

@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ('dept_id', 'name')

@admin.register(Semester)
class SemesterAdmin(admin.ModelAdmin):
    list_display = ('sem_id', 'sem_number', 'department', 'created_at')
    list_filter = ('department',)
    search_fields = ('department__name',)


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = ('courseid', 'course_name', 'department', 'semester', 'credit', 'instruction_mode', 'curriculum_mode', 'capacity')
    search_fields = ('courseid', 'course_name', 'department')
    list_filter = ('instruction_mode', 'curriculum_mode', 'semester', 'department')

@admin.register(Faculty)
class FacultyAdmin(admin.ModelAdmin):
    list_display = ('faculty_id', 'name', 'role', 'preference1', 'preference2', 'preference3')
    search_fields = ('faculty_id', 'name', 'role')
    list_filter = ('role', 'preference1', 'preference2', 'preference3')
    autocomplete_fields = ('preference1', 'preference2', 'preference3')


@admin.register(AcademicRequest)
class AcademicRequestAdmin(admin.ModelAdmin):
    list_display = (
        'request_id', 
        'semester', 
        'get_department_number',  # Use a method to show dept number
        'request_type', 
        'supervisor_required', 
        'faculty_supervisor_name', 
        'created_at'
    )
    list_filter = ('request_type', 'supervisor_required', 'semester')
    list_editable = ('faculty_supervisor_name',)
    search_fields = ('faculty_supervisor_name', 'department__dept_id', 'request_id')  # department__dept_id works for FK
    ordering = ('-created_at',)

    # Custom method to display department number
    def get_department_number(self, obj):
        return obj.department.dept_id
    get_department_number.short_description = 'Department Number'



@admin.register(Meeting)
class MeetingAdmin(admin.ModelAdmin):
    list_display = ['meeting_id', 'day', 'slot_start', 'slot_end', 'block_type']
    list_filter = ['block_type', 'day']


@admin.register(Room)
class RoomAdmin(admin.ModelAdmin):
    list_display = ('room_id', 'category', 'capacity')
    list_filter = ('category',)
    search_fields = ('room_id',)
    filter_horizontal = ('courses',)

