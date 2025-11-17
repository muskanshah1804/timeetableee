import os
import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "AITTGen.settings")
django.setup()

from ortools.sat.python import cp_model

# =====================================================================
#  EXPORT REAL DATA FROM DJANGO MODELS
# =====================================================================
def export_input_data():
    """
    Build solver input from real Django models.
    """
    from admin_side.models import Course, Room, Section, Meeting
    from admin_side.models import Faculty as FacultyModel

    # --------------------------------------------------------------
    # 1) BUILD TIME SLOTS
    # --------------------------------------------------------------
    meetings = list(Meeting.objects.all().order_by('day', 'slot_start'))
    if meetings:
        days = []
        slots_by_day = {}
        for m in meetings:
            d = m.day
            if d not in days:
                days.append(d)
                slots_by_day[d] = []
            slots_by_day[d].append((m.slot_start.strftime("%H:%M"), m.slot_end.strftime("%H:%M")))
        # canonical (day, slot_index)
        slots = []
        slots_per_day = max(len(v) for v in slots_by_day.values())
        for d in days:
            for i in range(len(slots_by_day[d])):
                slots.append((d, i))
    else:
        days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
        slots_per_day = 6
        slots = [(d, i) for d in days for i in range(slots_per_day)]

    # --------------------------------------------------------------
    # 2) SECTIONS
    # --------------------------------------------------------------
    sections = []
    section_size = {}
    section_objects = Section.objects.select_related("department_name", "semester").all()
    for sec in section_objects:
        sid = str(sec.section_id)
        sections.append(sid)
        section_size[sid] = sec.section_capacity

    # --------------------------------------------------------------
    # 3) COURSES
    # --------------------------------------------------------------
    courses = {}
    course_objects = Course.objects.select_related("semester", "department").all()

    for c in course_objects:
        cid = str(c.courseid)

        if c.instruction_mode in ("theory", "online"):
            ctype = "theory"
            classes_per_week = c.credit if c.credit > 0 else 1
            duration = 1
            room_types = ["Theory"]
        else:
            ctype = "practical"
            classes_per_week = 1
            duration = 2
            room_types = ["Lab"]

        courses[cid] = {
            "type": ctype,
            "classes_per_week": classes_per_week,
            "practical_duration_slots": duration,
            "is_elective": (c.curriculum_mode == "elective"),
            "required_room_types": room_types,
            "department": c.department.dept_id if c.department else None,
            "semester": c.semester.sem_number if c.semester else None,
        }

    # --------------------------------------------------------------
    # 4) MAP COURSES → SECTIONS (based on dept + semester)
    # --------------------------------------------------------------
    secs_by_dept_sem = {}
    for sec in section_objects:
        key = (sec.department_name.dept_id, sec.semester.sem_number)
        secs_by_dept_sem.setdefault(key, []).append(str(sec.section_id))

    # --------------------------------------------------------------
    # 5) ROOMS
    # --------------------------------------------------------------
    rooms = {}
    room_objects = Room.objects.prefetch_related("courses").all()

    for r in room_objects:
        rid = str(r.room_id)
        allowed_courses = [str(c.courseid) for c in r.courses.all()]
        rtype = ["Lab"] if r.category == "Lab" else ["Theory"]

        rooms[rid] = {
            "capacity": r.capacity,
            "types": rtype,
            "allowed_courses": allowed_courses,
            "availability": set(slots)
        }

    # --------------------------------------------------------------
    # 6) TEACHERS
    # --------------------------------------------------------------
    teachers = {}
    faculty_objects = FacultyModel.objects.all()

    for f in faculty_objects:
        tid = str(f.faculty_id)
        qualified = []

        for pref in ("preference1", "preference2", "preference3"):
            obj = getattr(f, pref, None)
            if obj:
                qualified.append(str(obj.courseid))

        if not qualified:
            qualified = list(courses.keys())

        teachers[tid] = {
            "qualified": qualified,
            "availability": set(slots),
        }

    return {
        "days": days,
        "slots_per_day": slots_per_day,
        "slots": slots,
        "sections": sections,
        "section_size": section_size,
        "courses": courses,
        "rooms": rooms,
        "teachers": teachers,
        "secs_by_dept_sem": secs_by_dept_sem,
    }

# =====================================================================
#  HELPER FUNCTIONS
# =====================================================================
def occupies(slot, start, dur):
    return start <= slot < start + dur

def can_use_room(room, course, sz):
    if room["capacity"] < sz:
        return False
    return any(rt in room["types"] for rt in course["required_room_types"])

def can_teach(teacher, course_id):
    return course_id in teacher["qualified"]

# =====================================================================
#  SOLVER
# =====================================================================
def build_and_solve(data, max_time_seconds=60):
    days = data["days"]
    slots_per_day = data["slots_per_day"]
    slots = data["slots"]
    sections = data["sections"]
    courses = data["courses"]
    rooms = data["rooms"]
    teachers = data["teachers"]
    section_size = data["section_size"]
    secs_by_dept_sem = data.get("secs_by_dept_sem", {})

    model = cp_model.CpModel()
    x = {}

    # VARIABLE CREATION
    for c_id, c in courses.items():
        dept = c.get("department")
        sem = c.get("semester")
        target_sections = secs_by_dept_sem.get((dept, sem), []) or sections
        duration = c.get("practical_duration_slots", 1)

        for s in target_sections:
            for day in days:
                for start_slot in range(slots_per_day):

                    if start_slot + duration > slots_per_day:
                        continue

                    for r_id, r in rooms.items():
                        if r["capacity"] < section_size[s]:
                            continue
                        if not any(rt in r["types"] for rt in c["required_room_types"]):
                            continue

                        for t_id, t in teachers.items():
                            if c_id not in t["qualified"]:
                                continue

                            var = model.NewBoolVar(
                                f"x_{s}_{c_id}_{day}_{start_slot}_{r_id}_{t_id}"
                            )
                            x[(s, c_id, day, start_slot, r_id, t_id)] = var

    # SECTION EXCLUSIVITY
    for s in sections:
        for day in days:
            for slot in range(slots_per_day):
                occ = []
                for key, var in x.items():
                    if key[0] == s and key[2] == day:
                        duration = courses[key[1]].get("practical_duration_slots", 1)
                        if key[3] <= slot < key[3] + duration:
                            occ.append(var)
                if occ:
                    model.Add(sum(occ) <= 1)

    # TEACHER EXCLUSIVITY
    for t_id in teachers:
        for day in days:
            for slot in range(slots_per_day):
                occ = []
                for key, var in x.items():
                    if key[5] == t_id and key[2] == day:
                        duration = courses[key[1]].get("practical_duration_slots", 1)
                        if key[3] <= slot < key[3] + duration:
                            occ.append(var)
                if occ:
                    model.Add(sum(occ) <= 1)

    # ROOM EXCLUSIVITY
    for r_id in rooms:
        for day in days:
            for slot in range(slots_per_day):
                occ = []
                for key, var in x.items():
                    if key[4] == r_id and key[2] == day:
                        duration = courses[key[1]].get("practical_duration_slots", 1)
                        if key[3] <= slot < key[3] + duration:
                            occ.append(var)
                if occ:
                    model.Add(sum(occ) <= 1)

    # WEEKLY HOURS (per section)
    for c_id, c in courses.items():
        dept = c.get("department")
        sem = c.get("semester")
        target_sections = secs_by_dept_sem.get((dept, sem), []) or sections
        for s in target_sections:
            session_vars = [
                v for k, v in x.items()
                if k[0] == s and k[1] == c_id
            ]
            model.Add(sum(session_vars) == c["classes_per_week"])

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = max_time_seconds
    solver.parameters.num_search_workers = 8

    status = solver.Solve(model)
    results = []

    if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        for key, var in x.items():
            if solver.Value(var):
                s, c_id, day, slot, r_id, t_id = key
                results.append({
                    "section": s,
                    "course": c_id,
                    "day": day,
                    "start_slot": slot,
                    "room": r_id,
                    "teacher": t_id,
                    "duration": courses[c_id].get("practical_duration_slots", 1)
                })

        return {"status": "ok", "assignments": results}

    return {"status": "infeasible"}



if __name__ == "__main__":
    data = export_input_data()
    print(build_and_solve(data))
