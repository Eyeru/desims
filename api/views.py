from invigilation.models import InvigilationAssignment
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response
from django.shortcuts import get_object_or_404
from courses.models import Course
from rooms.models import Room
from staff.models import Staff
from exams.models import Exam
from scheduling.models import ExamSchedule
from semester_setup.models import SemesterPlan
from datetime import date, timedelta
from django.db import transaction, IntegrityError
from api.serializers import StaffSerializer
from academics.models import ExamSession, Holiday, AcademicYear
from allocations.models import ExamRoomAllocation
from allocations.services import (
    allocate_exam_rooms,
    allocate_plan_rooms,
    RoomAllocationError,
)
from invigilation.services import (
    assign_invigilators,
    assign_all_invigilators,
    required_invigilators,
)


@api_view(["GET"])
def dashboard(request):

    plan = SemesterPlan.objects.filter(is_active=True,
                                       academic_year__is_active=True).first()

    active_plan = None

    if plan:
        active_plan = {
            "id": plan.id,
            "academic_year": plan.academic_year.name,
            "year_level": plan.year_level,
            "semester": plan.semester,
            "program_type": plan.program_type,
            "session_policy": plan.session_policy,
        }

    data = {
        "active_plan": active_plan,
        "statistics": {
            "courses": Course.objects.count(),
            "rooms": Room.objects.count(),
            "staff": Staff.objects.count(),
            "schedules": ExamSchedule.objects.count(),
        },
    }

    return Response(data)


@api_view(["GET", "POST"])
def academic_year_list(request):
    if request.method == "POST":
        name = request.data.get("name", "").strip()

        if not name:
            return Response(
                {"error": "Academic year name is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if AcademicYear.objects.filter(name=name).exists():
            return Response(
                {"error": "This academic year already exists."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        year = AcademicYear.objects.create(name=name)

        return Response(
            {
                "id": year.id,
                "name": year.name,
                "is_active": year.is_active,
            },
            status=status.HTTP_201_CREATED,
        )

    years = AcademicYear.objects.all().order_by("-name")

    data = [
        {
            "id": year.id,
            "name": year.name,
            "is_active": year.is_active,
        }
        for year in years
    ]

    return Response(data)


@api_view(["POST"])
def activate_academic_year(request, year_id):
    year = get_object_or_404(AcademicYear, id=year_id)

    # Deactivate any currently active academic year.
    AcademicYear.objects.filter(is_active=True).update(is_active=False)

    # Activate the selected academic year.
    year.is_active = True
    year.save(update_fields=["is_active"])

    return Response({
        "id": year.id,
        "name": year.name,
        "is_active": year.is_active,
        "message": f"Academic year {year.name} is now active.",
    })


@api_view(["GET", "POST"])
def course_list(request):
    if request.method == "POST":
        data = request.data

        required_fields = [
            "code",
            "title",
            "year_level",
            "semester",
            "program_type",
        ]

        for field in required_fields:
            if field not in data or data[field] in ("", None):
                return Response(
                    {"error": f"{field} is required."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        code = str(data["code"]).strip().upper()
        title = str(data["title"]).strip()
        program_type = data["program_type"]

        if not code or not title:
            return Response(
                {"error": "Course code and title cannot be blank."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if program_type not in ["REGULAR", "EXTENSION"]:
            return Response(
                {"error": "Invalid program type."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            year_level = int(data["year_level"])
            semester = int(data["semester"])
        except (ValueError, TypeError):
            return Response(
                {"error": "Year level and semester must be numbers."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if year_level < 1 or semester not in [1, 2]:
            return Response(
                {"error": "Invalid year level or semester."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        is_department_owned = data.get("is_department_owned", True)

        if not isinstance(is_department_owned, bool):
            return Response(
                {"error": "Course ownership must be true or false."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            course = Course.objects.create(
                code=code,
                title=title,
                year_level=year_level,
                semester=semester,
                program_type=program_type,
                is_department_owned=is_department_owned,
            )
        except IntegrityError:
            return Response(
                {
                    "error": (
                        "A course with this code, program type, "
                        "year level, and semester already exists."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            {
                "id": course.id,
                "code": course.code,
                "title": course.title,
                "year_level": course.year_level,
                "semester": course.semester,
                "program_type": course.program_type,
                "is_department_owned": course.is_department_owned,
            },
            status=status.HTTP_201_CREATED,
        )

    courses = Course.objects.all().order_by(
        "program_type", "year_level", "semester", "code"
    )

    response_data = [
        {
            "id": course.id,
            "code": course.code,
            "title": course.title,
            "year_level": course.year_level,
            "semester": course.semester,
            "program_type": course.program_type,
            "is_department_owned": course.is_department_owned,
        }
        for course in courses
    ]

    return Response(response_data)


@api_view(["PUT", "PATCH"])
def update_course(request, course_id):
    course = get_object_or_404(Course, id=course_id)
    data = request.data

    allowed_fields = [
        "code",
        "title",
        "year_level",
        "semester",
        "program_type",
        "is_department_owned",
    ]

    for field in data:
        if field not in allowed_fields:
            return Response(
                {"error": f"Invalid field: {field}."},
                status=status.HTTP_400_BAD_REQUEST,
            )

    if request.method == "PUT":
        required_fields = [
            "code",
            "title",
            "year_level",
            "semester",
            "program_type",
        ]

        for field in required_fields:
            if field not in data or data[field] in ("", None):
                return Response(
                    {"error": f"{field} is required for a PUT request."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

    updated_values = {
        "code": course.code,
        "title": course.title,
        "year_level": course.year_level,
        "semester": course.semester,
        "program_type": course.program_type,
        "is_department_owned": course.is_department_owned,
    }

    if "code" in data:
        updated_values["code"] = str(data["code"]).strip().upper()

    if "title" in data:
        updated_values["title"] = str(data["title"]).strip()

    if not updated_values["code"] or not updated_values["title"]:
        return Response(
            {"error": "Course code and title cannot be blank."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if "year_level" in data:
        try:
            updated_values["year_level"] = int(data["year_level"])
        except (ValueError, TypeError):
            return Response(
                {"error": "Year level must be a number."},
                status=status.HTTP_400_BAD_REQUEST,
            )

    if "semester" in data:
        try:
            updated_values["semester"] = int(data["semester"])
        except (ValueError, TypeError):
            return Response(
                {"error": "Semester must be a number."},
                status=status.HTTP_400_BAD_REQUEST,
            )

    if updated_values["year_level"] < 1:
        return Response(
            {"error": "Year level must be at least 1."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if updated_values["semester"] not in [1, 2]:
        return Response(
            {"error": "Semester must be 1 or 2."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if "program_type" in data:
        updated_values["program_type"] = data["program_type"]

    if updated_values["program_type"] not in ["REGULAR", "EXTENSION"]:
        return Response(
            {"error": "Invalid program type."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if "is_department_owned" in data:
        updated_values["is_department_owned"] = data["is_department_owned"]

    if not isinstance(updated_values["is_department_owned"], bool):
        return Response(
            {"error": "Course ownership must be true or false."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    for field, value in updated_values.items():
        setattr(course, field, value)

    try:
        course.save()
    except IntegrityError:
        return Response(
            {
                "error": (
                    "Another course already has this code, program type, "
                    "year level, and semester."
                )
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    return Response(
        {
            "id": course.id,
            "code": course.code,
            "title": course.title,
            "year_level": course.year_level,
            "semester": course.semester,
            "program_type": course.program_type,
            "is_department_owned": course.is_department_owned,
        }
    )


@api_view(["GET"])
def semester_plan_list(request):
    plans = SemesterPlan.objects.select_related(
        "academic_year"
    ).order_by("-created_at")

    data = [
        {
            "id": plan.id,
            "academic_year_id": plan.academic_year.id,
            "academic_year": plan.academic_year.name,
            "year_level": plan.year_level,
            "semester": plan.semester,
            "program_type": plan.program_type,
            "student_count": plan.student_count,
            "start_date": plan.start_date,
            "end_date": plan.end_date,
            "session_policy": plan.session_policy,
            "is_active": plan.is_active,
            "is_generated": plan.is_generated,
        }
        for plan in plans
    ]

    return Response(data)


@api_view(["POST"])
def create_semester_plan(request):
    data = request.data

    required_fields = [
        "academic_year_id",
        "year_level",
        "semester",
        "program_type",
        "student_count",
        "start_date",
        "end_date",
    ]

    for field in required_fields:
        if data.get(field) in (None, ""):
            return Response(
                {"error": f"{field} is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

    try:
        year_level = int(data["year_level"])
        semester = int(data["semester"])
        student_count = int(data["student_count"])
        start_date = date.fromisoformat(data["start_date"])
        end_date = date.fromisoformat(data["end_date"])
    except (ValueError, TypeError):
        return Response(
            {
                "error": (
                    "Please provide valid numbers and dates in YYYY-MM-DD "
                    "format."
                )
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    if year_level < 1 or semester not in (1, 2) or student_count < 1:
        return Response(
            {"error": "Year level, semester, or student count is invalid."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if end_date < start_date:
        return Response(
            {"error": "End date cannot be before start date."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    program_type = data["program_type"]
    if program_type not in ("REGULAR", "EXTENSION"):
        return Response(
            {"error": "Program type must be REGULAR or EXTENSION."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    session_policy = data.get("session_policy", "MIXED")
    if session_policy not in ("MORNING", "AFTERNOON", "MIXED"):
        return Response(
            {"error": "Invalid session policy."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    academic_year = get_object_or_404(
        AcademicYear,
        id=data["academic_year_id"],
    )
    if SemesterPlan.objects.filter(
        academic_year=academic_year,
        year_level=year_level,
        semester=semester,
        program_type=program_type,
    ).exists():
        return Response(
            {
                "error": (
                    "A semester plan already exists for this "
                    "academic year, year level, semester, "
                    "and program type."
                )
            },
            status=status.HTTP_400_BAD_REQUEST,
        )
    plan = SemesterPlan.objects.create(
        academic_year=academic_year,
        year_level=year_level,
        semester=semester,
        program_type=program_type,
        student_count=student_count,
        start_date=start_date,
        end_date=end_date,
        session_policy=session_policy,
        is_active=False,
    )

    return Response(
        {
            "id": plan.id,
            "academic_year_id": plan.academic_year_id,
            "academic_year": plan.academic_year.name,
            "year_level": plan.year_level,
            "semester": plan.semester,
            "program_type": plan.program_type,
            "student_count": plan.student_count,
            "start_date": plan.start_date,
            "end_date": plan.end_date,
            "session_policy": plan.session_policy,
            "is_active": plan.is_active,
            "is_generated": plan.is_generated,
        },
        status=status.HTTP_201_CREATED,
    )


@api_view(["PUT"])
def update_semester_plan(request, plan_id):
    plan = get_object_or_404(SemesterPlan, id=plan_id)

    data = request.data

    schedules = ExamSchedule.objects.filter(plan=plan)

    # Protect finalized timetables.
    if schedules.filter(is_final=True).exists():
        return Response(
            {"error": "Cannot edit a finalized timetable."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    # Fields that can be edited.
    start_date = data.get("start_date", plan.start_date)
    end_date = data.get("end_date", plan.end_date)

    # Lock fields that determine which exams belong to this plan.
    locked_fields = {
        "academic_year_id": plan.academic_year_id,
        "year_level": plan.year_level,
        "semester": plan.semester,
        "program_type": plan.program_type,
        "student_count": plan.student_count,
    }

    has_exam_records = (
        plan.is_generated
        or Exam.objects.filter(
            academic_year=plan.academic_year,
            semester=plan.semester,
            course__year_level=plan.year_level,
            course__program_type=plan.program_type,
        ).exists()
    )

    if has_exam_records:
        changed_fields = [
            field
            for field, current_value in locked_fields.items()
            if field in data
            and str(data[field]) != str(current_value)
        ]

        if changed_fields:
            return Response(
                {
                    "error": (
                        "These fields cannot be changed after "
                        "exam records are generated: "
                        + ", ".join(changed_fields)
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

    # Session policy cannot change after schedules exist.
    if schedules.exists() and "session_policy" in data:
        if data["session_policy"] != plan.session_policy:
            return Response(
                {
                    "error": (
                        "Session policy cannot be changed after "
                        "exam schedules have been generated."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

    # Validate dates.
    try:
        if isinstance(start_date, str):
            start_date = date.fromisoformat(start_date)

        if isinstance(end_date, str):
            end_date = date.fromisoformat(end_date)

    except (ValueError, TypeError):
        return Response(
            {"error": "Invalid date format. Use YYYY-MM-DD."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if end_date < start_date:
        return Response(
            {"error": "End date cannot be before start date."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    # Validate existing schedules against the revised period.
    existing_dates = list(
        schedules.values_list("date", flat=True).distinct()
    )

    if any(
        exam_date < start_date or exam_date > end_date
        for exam_date in existing_dates
    ):
        return Response(
            {
                "error": (
                    "The revised exam period cannot exclude "
                    "existing scheduled exams."
                )
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    holidays = set(
        Holiday.objects.filter(
            date__range=(start_date, end_date)
        ).values_list("date", flat=True)
    )

    for exam_date in existing_dates:
        if exam_date in holidays:
            return Response(
                {
                    "error": (
                        f"{exam_date} is a holiday. "
                        "Existing exams cannot be scheduled on holidays."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        if (
            plan.program_type == "REGULAR"
            and exam_date.weekday() >= 5
        ):
            return Response(
                {
                    "error": (
                        f"{exam_date} is a weekend. "
                        "Regular exams cannot be scheduled on weekends."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

    existing_dates.sort()

    for index in range(1, len(existing_dates)):
        if (existing_dates[index] - existing_dates[index - 1]).days < 2:
            return Response(
                {
                    "error": (
                        "The existing timetable violates "
                        "the one-day gap rule."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

    # Validate session policy.
    session_policy = data.get(
        "session_policy", plan.session_policy
    )

    if session_policy not in ["MORNING", "AFTERNOON", "MIXED"]:
        return Response(
            {"error": "Invalid session policy."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    # Validate duplicate plans if identifying fields are editable.
    academic_year_id = data.get(
        "academic_year_id", plan.academic_year_id
    )
    year_level = data.get("year_level", plan.year_level)
    semester = data.get("semester", plan.semester)
    program_type = data.get("program_type", plan.program_type)

    if SemesterPlan.objects.filter(
        academic_year_id=academic_year_id,
        year_level=year_level,
        semester=semester,
        program_type=program_type,
    ).exclude(id=plan.id).exists():
        return Response(
            {"error": "A Semester Plan with these details already exists."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    plan.start_date = start_date
    plan.end_date = end_date
    plan.session_policy = session_policy

    plan.save()

    return Response({
        "message": "Semester Plan updated successfully.",
        "plan": {
            "id": plan.id,
            "academic_year_id": plan.academic_year_id,
            "academic_year": plan.academic_year.name,
            "year_level": plan.year_level,
            "semester": plan.semester,
            "program_type": plan.program_type,
            "student_count": plan.student_count,
            "start_date": plan.start_date,
            "end_date": plan.end_date,
            "session_policy": plan.session_policy,
            "is_active": plan.is_active,
            "is_generated": plan.is_generated,
        },
    })



@api_view(["POST"])
def activate_semester_plan(request, plan_id):
    plan = get_object_or_404(
        SemesterPlan,
        id=plan_id,
    )

    # Deactivate every active semester plan,
    # regardless of its academic year.
    SemesterPlan.objects.filter(
        is_active=True,
    ).update(is_active=False)

    # Activate only the selected plan.
    plan.is_active = True
    plan.save(update_fields=["is_active"])

    return Response({
        "id": plan.id,
        "academic_year": plan.academic_year.name,
        "year_level": plan.year_level,
        "semester": plan.semester,
        "program_type": plan.program_type,
        "is_active": plan.is_active,
        "message": "Semester plan activated successfully.",
    })


@api_view(["GET"])
def semester_plan_courses(request, plan_id):
    plan = get_object_or_404(
        SemesterPlan,
        id=plan_id,
    )

    courses = Course.objects.filter(
        year_level=plan.year_level,
        semester=plan.semester,
        program_type=plan.program_type,
    ).order_by("code")

    data = [
        {
            "id": course.id,
            "code": course.code,
            "title": course.title,
            "year_level": course.year_level,
            "semester": course.semester,
            "program_type": course.program_type,
        }
        for course in courses
    ]

    return Response({
        "plan_id": plan.id,
        "academic_year": plan.academic_year.name,
        "year_level": plan.year_level,
        "semester": plan.semester,
        "program_type": plan.program_type,
        "course_count": len(data),
        "courses": data,
    })


@api_view(["POST"])
def generate_plan_exams(request, plan_id):
    plan = get_object_or_404(
        SemesterPlan.objects.select_related("academic_year"),
        id=plan_id,
    )

    if ExamSchedule.objects.filter(
        plan=plan,
        is_final=True
    ).exists():
        return Response(
            {
                "error": (
                    "This timetable has been finalized. "
                    "Reopen it before modifying exam records."
                )
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    courses = Course.objects.filter(
        year_level=plan.year_level,
        semester=plan.semester,
        program_type=plan.program_type,
    ).order_by("code")

    if not courses.exists():
        return Response(
            {
                "error": (
                    "No matching courses found. "
                    "Add or correct the course records first."
                )
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    created_count = 0
    existing_count = 0

    for course in courses:
        exam, created = Exam.objects.get_or_create(
            academic_year=plan.academic_year,
            course=course,
            semester=plan.semester,
            defaults={
                "total_students": plan.student_count,
            },
        )

        if created:
            created_count += 1
        else:
            existing_count += 1
    if not plan.is_generated:
        plan.is_generated = True
        plan.save(update_fields=["is_generated"])
    return Response(
        {
            "plan_id": plan.id,
            "academic_year": plan.academic_year.name,
            "year_level": plan.year_level,
            "semester": plan.semester,
            "program_type": plan.program_type,
            "created_count": created_count,
            "existing_count": existing_count,
            "message": (
                f"{created_count} exam record(s) created; "
                f"{existing_count} already existed."
            ),
        },
        status=status.HTTP_200_OK,
    )


@api_view(["POST"])
def generate_plan_schedule(request, plan_id):
    plan = get_object_or_404(
        SemesterPlan.objects.select_related("academic_year"),
        id=plan_id,
    )

    # Get all exams belonging to this plan.
    exams = Exam.objects.filter(
        academic_year=plan.academic_year,
        semester=plan.semester,
        course__year_level=plan.year_level,
        course__program_type=plan.program_type,
    ).order_by("course__code")

    if not exams.exists():
        return Response(
            {"error": "Generate exam records before scheduling."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    # Do not overwrite existing schedules.
    existing_schedules = ExamSchedule.objects.filter(plan=plan)
    # Do not regenerate a finalized timetable.
    if existing_schedules.filter(is_final=True).exists():
        return Response(
            {
                "error": (
                    "This timetable has been finalized. "
                    "Reopen it before generating a new schedule."
                )
            },
            status=status.HTTP_400_BAD_REQUEST,
        )
    # Identify exams that do not have schedules anywhere.
    unscheduled_exams = exams.exclude(
        examschedule__isnull=False
    )
    
    if not unscheduled_exams.exists():
        schedule_data = [
            {
                "id": schedule.id,
                "exam_code": schedule.exam.course.code,
                "exam_title": schedule.exam.course.title,
                "date": schedule.date,
                "session": schedule.session.name,
                "is_auto": schedule.is_auto,
                "is_final": schedule.is_final,
            }
            for schedule in existing_schedules.select_related(
                "exam__course",
                "session",
            ).order_by("date", "session__start_time")
        ]

        return Response(
            {
                "plan_id": plan.id,
                "scheduled_count": len(schedule_data),
                "newly_scheduled_count": 0,
                "schedules": schedule_data,
                "message": "All exams already have schedules.",
            },
            status=status.HTTP_200_OK,
        )

    # Find eligible sessions.
    if plan.session_policy == "MORNING":
        sessions = ExamSession.objects.filter(name="MORNING")
    elif plan.session_policy == "AFTERNOON":
        sessions = ExamSession.objects.filter(name="AFTERNOON")
    else:
        sessions = ExamSession.objects.all().order_by("id")

    if not sessions.exists():
        return Response(
            {"error": "No suitable exam sessions are configured."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    # Find holidays.
    holidays = set(
        Holiday.objects.filter(
            date__range=(plan.start_date, plan.end_date)
        ).values_list("date", flat=True)
    )

    # Find eligible dates.
    eligible_dates = []
    current_date = plan.start_date

    while current_date <= plan.end_date:
        is_weekend = current_date.weekday() >= 5
        is_holiday = current_date in holidays

        if plan.program_type == "REGULAR":
            if not is_weekend and not is_holiday:
                eligible_dates.append(current_date)
        else:
            if not is_holiday:
                eligible_dates.append(current_date)

        current_date += timedelta(days=1)

    # Get dates already occupied by existing schedules.
    occupied_dates = set(
        ExamSchedule.objects.filter(
            plan=plan,
        ).values_list("date", flat=True)
    )

    # Select new dates while maintaining at least one full day
    # between all exam dates.
    selected_dates = []

    for exam_date in eligible_dates:
        if any(
            abs((exam_date - occupied_date).days) < 2
            for occupied_date in occupied_dates
        ):
            continue

        if any(
            abs((exam_date - selected_date).days) < 2
            for selected_date in selected_dates
        ):
            continue

        selected_dates.append(exam_date)

        if len(selected_dates) == unscheduled_exams.count():
            break

    if len(selected_dates) < unscheduled_exams.count():
        return Response(
            {
                "error": (
                    "Not enough eligible dates for all exams. "
                    "Extend the exam period or review the scheduling rules."
                )
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    # Create schedules safely.
    created_schedules = []

    try:
        with transaction.atomic():
            for index, exam in enumerate(unscheduled_exams):
                session = sessions[index % len(sessions)]

                schedule = ExamSchedule.objects.create(
                    plan=plan,
                    exam=exam,
                    date=selected_dates[index],
                    session=session,
                    is_auto=True,
                    is_final=False,
                )

                created_schedules.append({
                    "exam_code": exam.course.code,
                    "exam_title": exam.course.title,
                    "date": schedule.date,
                    "session": schedule.session.name,
                })

    except Exception as exc:
        return Response(
            {"error": f"Schedule generation failed: {str(exc)}"},
            status=status.HTTP_400_BAD_REQUEST,
        )

        # Return the complete timetable, including previously scheduled exams.
    all_schedules = ExamSchedule.objects.filter(
        plan=plan
    ).select_related(
        "exam__course",
        "session",
    ).order_by("date", "session__start_time")

    schedule_data = [
        {
            "id": schedule.id,
            "exam_code": schedule.exam.course.code,
            "exam_title": schedule.exam.course.title,
            "date": schedule.date,
            "session": schedule.session.name,
            "is_auto": schedule.is_auto,
            "is_final": schedule.is_final,
        }
        for schedule in all_schedules
    ]

    return Response(
        {
            "plan_id": plan.id,
            "scheduled_count": len(schedule_data),
            "newly_scheduled_count": len(created_schedules),
            "schedules": schedule_data,
            "message": (
                f"{len(created_schedules)} new exam(s) scheduled successfully."
            ),
        },
        status=status.HTTP_200_OK,
    )


@api_view(["GET"])
def semester_plan_schedule(request, plan_id):
    plan = get_object_or_404(SemesterPlan, id=plan_id)

    schedules = ExamSchedule.objects.filter(
        plan=plan
    ).select_related(
        "exam__course",
        "session",
    ).order_by("date", "session__start_time")

    schedule_data = []

    for schedule in schedules:
        schedule_data.append({
            "id": schedule.id,
            "exam_code": schedule.exam.course.code,
            "exam_title": schedule.exam.course.title,
            "date": schedule.date,
            "session": schedule.session.name,
            "is_auto": schedule.is_auto,
            "is_final": schedule.is_final,
        })

    return Response({
        "plan_id": plan.id,
        "scheduled_count": len(schedule_data),
        "schedules": schedule_data,
    })


@api_view(["POST"])
def finalize_semester_plan_schedule(request, plan_id):
    plan = get_object_or_404(SemesterPlan, id=plan_id)

    schedules = ExamSchedule.objects.filter(plan=plan)

    if not schedules.exists():
        return Response(
            {"message": "There are no exam schedules to finalize."},
            status=status.HTTP_400_BAD_REQUEST
        )

    if schedules.filter(is_final=False).exists():
        schedules.update(is_final=True)

    return Response({
        "status": "success",
        "message": "Examination timetable finalized successfully.",
        "plan_id": plan.id,
        "finalized_count": schedules.count(),
    })


def room_response_data(room):
    return {
        "id": room.id,
        "name": room.name,
        "building": room.building,
        "physical_capacity": room.physical_capacity,
        "exam_capacity": room.exam_capacity,
        "room_type": room.room_type,
        "is_active": room.is_active,
        "department": room.department,
    }


@api_view(["GET", "POST"])
def room_list(request):
    if request.method == "POST":
        data = request.data

        required_fields = [
            "name",
            "building",
            "physical_capacity",
            "exam_capacity",
            "room_type",
        ]

        for field in required_fields:
            if field not in data or data[field] in ("", None):
                return Response(
                    {"error": f"{field} is required."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        name = str(data["name"]).strip()
        building = str(data["building"]).strip()
        department = data.get("department")

        if not name or not building:
            return Response(
                {"error": "Room name and building cannot be blank."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if department is not None:
            department = str(department).strip() or None

        room_type = data["room_type"]

        if room_type not in ["CLASSROOM", "HALL"]:
            return Response(
                {"error": "Room type must be CLASSROOM or HALL."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            physical_capacity = int(data["physical_capacity"])
            exam_capacity = int(data["exam_capacity"])
        except (ValueError, TypeError):
            return Response(
                {"error": "Room capacities must be whole numbers."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if physical_capacity < 1 or exam_capacity < 1:
            return Response(
                {"error": "Room capacities must be greater than zero."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if exam_capacity > physical_capacity:
            return Response(
                {"error": "Exam capacity cannot exceed physical capacity."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        is_active = data.get("is_active", True)

        if not isinstance(is_active, bool):
            return Response(
                {"error": "Room active status must be true or false."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        room = Room.objects.create(
            name=name,
            building=building,
            physical_capacity=physical_capacity,
            exam_capacity=exam_capacity,
            room_type=room_type,
            is_active=is_active,
            department=department,
        )

        return Response(
            room_response_data(room),
            status=status.HTTP_201_CREATED,
        )

    rooms = Room.objects.all().order_by("building", "name")

    return Response([
        room_response_data(room)
        for room in rooms
    ])


@api_view(["PATCH"])
def update_room(request, room_id):
    room = get_object_or_404(Room, id=room_id)
    data = request.data

    allowed_fields = [
        "name",
        "building",
        "physical_capacity",
        "exam_capacity",
        "room_type",
        "is_active",
        "department",
    ]

    for field in data:
        if field not in allowed_fields:
            return Response(
                {"error": f"Invalid field: {field}."},
                status=status.HTTP_400_BAD_REQUEST,
            )

    if not data:
        return Response(
            {"error": "No update data provided."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    updated = {
        "name": room.name,
        "building": room.building,
        "physical_capacity": room.physical_capacity,
        "exam_capacity": room.exam_capacity,
        "room_type": room.room_type,
        "is_active": room.is_active,
        "department": room.department,
    }

    if "name" in data:
        updated["name"] = str(data["name"]).strip()

    if "building" in data:
        updated["building"] = str(data["building"]).strip()

    if not updated["name"] or not updated["building"]:
        return Response(
            {"error": "Room name and building cannot be blank."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    for field in ["physical_capacity", "exam_capacity"]:
        if field in data:
            try:
                updated[field] = int(data[field])
            except (ValueError, TypeError):
                return Response(
                    {"error": f"{field} must be a whole number."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

    if updated["physical_capacity"] < 1 or updated["exam_capacity"] < 1:
        return Response(
            {"error": "Room capacities must be greater than zero."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if updated["exam_capacity"] > updated["physical_capacity"]:
        return Response(
            {"error": "Exam capacity cannot exceed physical capacity."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if "room_type" in data:
        updated["room_type"] = data["room_type"]

    if updated["room_type"] not in ["CLASSROOM", "HALL"]:
        return Response(
            {"error": "Room type must be CLASSROOM or HALL."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if "is_active" in data:
        updated["is_active"] = data["is_active"]

        # Prevent deactivation when future or today's exams use this room.
        if room.is_active and updated["is_active"] is False:
            has_upcoming_exams = ExamRoomAllocation.objects.filter(
                room=room,
                exam_schedule__isnull=False,
                exam_schedule__date__gte=date.today(),
            ).exists()

            if has_upcoming_exams:
                return Response(
                    {
                        "error": (
                            "This room cannot be deactivated because it "
                            "is assigned to an upcoming exam. "
                            "Reassign the exam first."
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

    if not isinstance(updated["is_active"], bool):
        return Response(
            {"error": "Room active status must be true or false."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if "department" in data:
        department = data["department"]
        updated["department"] = (
            str(department).strip() or None
            if department is not None
            else None
        )

    for field, value in updated.items():
        setattr(room, field, value)

    room.save()

    return Response(room_response_data(room))


@api_view(["POST"])
def allocate_exam_rooms_view(request, schedule_id):
    exam_schedule = get_object_or_404(
        ExamSchedule,
        id=schedule_id,
    )

    try:
        result = allocate_exam_rooms(exam_schedule)

        return Response(
            {
                "message": "Rooms allocated successfully.",
                "data": result,
            },
            status=status.HTTP_200_OK,
        )

    except RoomAllocationError as error:
        return Response(
            {"error": str(error)},
            status=status.HTTP_400_BAD_REQUEST,
        )


@api_view(["POST"])
def allocate_plan_rooms_view(request, plan_id):
    plan = get_object_or_404(
        SemesterPlan,
        id=plan_id,
    )

    result = allocate_plan_rooms(plan.id)

    return Response(
        {
            "message": "Batch room allocation completed.",
            "data": result,
        },
        status=status.HTTP_200_OK,
    )


@api_view(["GET", "POST"])
def staff_list(request):
    if request.method == "GET":
        staff_members = Staff.objects.all().order_by("first_name", "last_name")
        serializer = StaffSerializer(staff_members, many=True)
        return Response(serializer.data)

    serializer = StaffSerializer(data=request.data)

    if serializer.is_valid():
        serializer.save()
        return Response(
            serializer.data,
            status=status.HTTP_201_CREATED,
        )

    return Response(
        serializer.errors,
        status=status.HTTP_400_BAD_REQUEST,
    )


@api_view(["PATCH"])
def update_staff(request, staff_id):
    staff_member = get_object_or_404(Staff, id=staff_id)

    serializer = StaffSerializer(
        staff_member,
        data=request.data,
        partial=True,
    )

    if serializer.is_valid():
        serializer.save()
        return Response(serializer.data)

    return Response(
        serializer.errors,
        status=status.HTTP_400_BAD_REQUEST,
    )


def invigilation_assignment_data(assignment):
    return {
        "id": assignment.id,
        "staff_id": assignment.staff.id,
        "staff_name": (
            f"{assignment.staff.first_name} "
            f"{assignment.staff.last_name}"
        ),
        "is_auto": assignment.is_auto,
    }


@api_view(["GET"])
def semester_plan_invigilation(request, plan_id):
    plan = get_object_or_404(SemesterPlan, id=plan_id)

    schedules = (
        ExamSchedule.objects.filter(plan=plan)
        .select_related("exam__course", "session")
        .prefetch_related(
            "room_allocations__room",
            "room_allocations__invigilator_assignments__staff",
            "invigilationassignment_set__staff",
        )
        .order_by("date", "session__start_time")
    )

    schedule_data = []

    for schedule in schedules:
        allocations = schedule.room_allocations.all()

        rooms = [
            {
                "id": allocation.room.id,
                "name": allocation.room.name,
                "building": allocation.room.building,
                "room_type": allocation.room.room_type,
                "allocated_students": allocation.allocated_students,
                "invigilators": [
                    invigilation_assignment_data(assignment)
                    for assignment in allocation.invigilator_assignments.all()
                ],
            }
            for allocation in allocations
        ]

        assignments = schedule.invigilationassignment_set.all()

        assigned_invigilators = [
            invigilation_assignment_data(assignment)
            for assignment in assignments
        ]

        required = required_invigilators(schedule)
        assigned = len(assigned_invigilators)

        schedule_data.append({
            "schedule_id": schedule.id,
            "exam_code": schedule.exam.course.code,
            "exam_title": schedule.exam.course.title,
            "date": schedule.date,
            "session": schedule.session.name,
            "student_count": schedule.exam.total_students,
            "rooms": rooms,
            "required_invigilators": required,
            "assigned_invigilators": assigned_invigilators,
            "assigned_count": assigned,
            "remaining_count": max(required - assigned, 0),
        })

    return Response({
        "plan_id": plan.id,
        "program_type": plan.program_type,
        "is_active": plan.is_active,
        "scheduled_count": len(schedule_data),
        "schedules": schedule_data,
    })


@api_view(["POST"])
def assign_exam_invigilators_view(request, schedule_id):
    schedule = get_object_or_404(
        ExamSchedule,
        id=schedule_id,
    )

    result = assign_invigilators(schedule)

    assignments = [
        invigilation_assignment_data(assignment)
        for assignment in result["assignments"]
    ]

    response_data = {
        "status": result["status"],
        "message": result["message"],
        "assignments": assignments,
    }

    response_status = (
        status.HTTP_200_OK
        if result["status"] in ("success", "skipped")
        else status.HTTP_400_BAD_REQUEST
    )

    return Response(response_data, status=response_status)


@api_view(["POST"])
def assign_plan_invigilators_view(request, plan_id):
    plan = get_object_or_404(SemesterPlan, id=plan_id)

    schedules = (
        ExamSchedule.objects.filter(plan=plan)
        .select_related("plan", "exam__course", "session")
        .order_by("date", "session__start_time")
    )

    if not schedules.exists():
        return Response(
            {"error": "No scheduled exams found for this plan."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    results = assign_all_invigilators(schedules)

    response_results = []

    for result in results:
        assignments = [
            invigilation_assignment_data(assignment)
            for assignment in result["assignments"]
        ]

        response_results.append({
            "schedule_id": result["schedule"].id,
            "exam_code": result["schedule"].exam.course.code,
            "status": result["status"],
            "message": result["message"],
            "assignments": assignments,
        })

    summary = {
        "success_count": sum(
            item["status"] == "success" for item in response_results
        ),
        "skipped_count": sum(
            item["status"] == "skipped" for item in response_results
        ),
        "failed_count": sum(
            item["status"] == "failed" for item in response_results
        ),
    }

    return Response({
        "plan_id": plan.id,
        "summary": summary,
        "results": response_results,
        "message": "Batch invigilation assignment completed.",
    })


@api_view(["GET"])
def annual_report(request):
    academic_year_id = request.query_params.get("academic_year_id")

    if not academic_year_id:
        return Response(
            {"error": "Academic year is required."},
            status=status.HTTP_400_BAD_REQUEST
        )

    academic_year = get_object_or_404(
        AcademicYear,
        id=academic_year_id
    )

    exams = Exam.objects.filter(academic_year=academic_year)

    schedules = ExamSchedule.objects.filter(
        exam__academic_year=academic_year
    )

    plans = SemesterPlan.objects.filter(
        academic_year=academic_year
    )

    room_allocations = ExamRoomAllocation.objects.filter(
        exam_schedule__exam__academic_year=academic_year
    )

    invigilation_assignments = InvigilationAssignment.objects.filter(
        exam_schedule__exam__academic_year=academic_year
    )

    scheduled_exam_ids = schedules.values_list("exam_id", flat=True)
    allocated_schedule_ids = room_allocations.values_list(
        "exam_schedule_id", flat=True
    )
    assigned_schedule_ids = invigilation_assignments.values_list(
        "exam_schedule_id", flat=True
    )

    plans_with_schedules = schedules.filter(
        plan__isnull=False
    ).values_list("plan_id", flat=True).distinct()

    return Response({
        "academic_year": {
            "id": academic_year.id,
            "name": academic_year.name,
        },

        "exam_scheduling": {
            "total_exams": exams.count(),
            "total_schedules": schedules.count(),
            "exams_without_schedules": exams.exclude(
                id__in=scheduled_exam_ids
            ).count(),
            "finalized_schedules": schedules.filter(
                is_final=True
            ).count(),
            "pending_schedules": schedules.filter(
                is_final=False
            ).count(),
            "morning_schedules": schedules.filter(
                session__name="MORNING"
            ).count(),
            "afternoon_schedules": schedules.filter(
                session__name="AFTERNOON"
            ).count(),
        },

        "room_allocation": {
            "total_allocations": room_allocations.count(),
            "exams_with_rooms": room_allocations.values(
                "exam_schedule__exam_id"
            ).distinct().count(),
            "exams_without_rooms": schedules.exclude(
                id__in=allocated_schedule_ids
            ).count(),
            "rooms_used": room_allocations.values(
                "room_id"
            ).distinct().count(),
            "students_allocated": sum(
                room_allocations.values_list(
                    "allocated_students", flat=True
                )
            ),
        },

        "invigilation": {
            "total_assignments": invigilation_assignments.count(),
            "staff_involved": invigilation_assignments.values(
                "staff_id"
            ).distinct().count(),
            "exams_without_invigilators": schedules.exclude(
                id__in=assigned_schedule_ids
            ).count(),
        },

        "semester_plans": {
            "total_plans": plans.count(),
            "generated_plans": plans.filter(
                is_generated=True
            ).count(),
            "plans_with_schedules": plans.filter(
                id__in=plans_with_schedules
            ).count(),
            "plans_without_schedules": plans.exclude(
                id__in=plans_with_schedules
            ).count(),
        },
    })
