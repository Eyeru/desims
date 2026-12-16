
from django.db import transaction
from django.db.models import Count

from staff.models import Staff
from rooms.models import Room
from allocations.models import ExamRoomAllocation
from .models import InvigilationAssignment


# -----------------------------
# REQUIRED INVIGILATORS RULE
# -----------------------------
def required_invigilators(schedule):
    """
    Classroom = 1 invigilator
    Hall = 2 invigilators
    """
    total = 0

    allocations = ExamRoomAllocation.objects.filter(
        exam_schedule=schedule
    ).select_related("room")

    for allocation in allocations:
        if allocation.room.room_type == Room.HALL:
            total += 2
        else:
            total += 1

    return total


# ELIGIBLE STAFF RULE
def eligible_staff(program_type):
    """
    Regular exams:
        All active instructors are eligible.

    Extension exams:
        Only active EXTENSION and BOTH staff are eligible.

    Technical assistants:
        Never eligible.
    """
    staff = Staff.objects.filter(
        is_active=True,
        staff_type=Staff.INSTRUCTOR,
        )

    if program_type == "EXTENSION":
        staff = staff.filter(
            program_type__in=[
                Staff.EXTENSION, 
                Staff.BOTH]
        )

    return staff


# STAFF SELECTION
def available_staff(schedule, max_per_day=2):
    """
    Return eligible instructors who:
    - Are not assigned to another exam in the same session.
    - Have fewer than max_per_day assignments on that date.
    """

    # Staff already assigned to another exam at the same time.
    busy_staff_ids = InvigilationAssignment.objects.filter(
        exam_schedule__date=schedule.date,
        exam_schedule__session=schedule.session,
    ).exclude(
        exam_schedule=schedule
    ).values_list("staff_id", flat=True)

    # Staff who have reached the daily assignment limit.
    overloaded_staff_ids = (
        InvigilationAssignment.objects.filter(
            exam_schedule__date=schedule.date
        )
        .values("staff_id")
        .annotate(total=Count("id"))
        .filter(total__gte=max_per_day)
        .values_list("staff_id", flat=True)
    )

    return (
        eligible_staff(schedule.plan.program_type)
        .exclude(id__in=busy_staff_ids)
        .exclude(id__in=overloaded_staff_ids)
    )


# -----------------------------
# ASSIGN INVIGILATORS
# -----------------------------

@transaction.atomic
def assign_invigilators(schedule):
    """
    Assign invigilators to individual room allocations.

    Classroom = 1 invigilator
    Hall = 2 invigilators

    Preserve existing assignments and fill only remaining positions.
    Automatic assignments are all-or-nothing.
    """

    if not schedule.plan:
        return {
            "status": "failed",
            "message": "This exam schedule has no semester plan.",
            "assignments": [],
        }

    if not schedule.plan.is_active:
        return {
            "status": "failed",
            "message": "The semester plan is not active.",
            "assignments": [],
        }

    allocations = list(
        ExamRoomAllocation.objects.filter(
            exam_schedule=schedule
        ).select_related("room").order_by("id")
    )

    if not allocations:
        return {
            "status": "failed",
            "message": "No room allocations found for this exam.",
            "assignments": [],
        }

    existing = list(
        InvigilationAssignment.objects.filter(
            exam_schedule=schedule
        ).select_related("staff", "room_allocation__room")
    )

    # Validate eligibility of existing assignments.
    eligible_staff_ids = set(
        eligible_staff(
            schedule.plan.program_type
        ).values_list("id", flat=True)
    )

    invalid_assignments = [
        assignment
        for assignment in existing
        if assignment.staff_id not in eligible_staff_ids
    ]

    if invalid_assignments:
        invalid_names = [
            str(assignment.staff)
            for assignment in invalid_assignments
        ]

        return {
            "status": "failed",
            "message": (
                "Existing assignments include ineligible staff: "
                + ", ".join(invalid_names)
            ),
            "assignments": existing,
        }

    # Validate simultaneous assignments.
    existing_staff_ids = {
        assignment.staff_id for assignment in existing
    }

    busy_existing_staff_ids = set(
        InvigilationAssignment.objects.filter(
            staff_id__in=existing_staff_ids,
            exam_schedule__date=schedule.date,
            exam_schedule__session=schedule.session,
        )
        .exclude(exam_schedule=schedule)
        .values_list("staff_id", flat=True)
    )

    if busy_existing_staff_ids:
        return {
            "status": "failed",
            "message": (
                "Some existing invigilators are already assigned "
                "to another exam in the same session."
            ),
            "assignments": existing,
        }

    # Validate the maximum of two assignments per day.
    daily_load = (
        InvigilationAssignment.objects.filter(
            staff_id__in=existing_staff_ids,
            exam_schedule__date=schedule.date,
        )
        .values("staff_id")
        .annotate(total=Count("id"))
    )

    overloaded_existing_staff_ids = {
        item["staff_id"]
        for item in daily_load
        if item["total"] > 2
    }

    if overloaded_existing_staff_ids:
        return {
            "status": "failed",
            "message": (
                "Some existing invigilators exceed the maximum "
                "of two assignments per day."
            ),
            "assignments": existing,
        }

    # Build the required positions for each room.
    room_slots = []

    for allocation in allocations:
        required_for_room = (
            2 if allocation.room.room_type == Room.HALL else 1
        )

        room_slots.extend([allocation] * required_for_room)

    required = len(room_slots)

    if len(existing) > required:
        return {
            "status": "failed",
            "message":
            "Existing assignments exceed the required number of invigilators.",
            "assignments": existing,
        }

    # Count positions already occupied by linked assignments.
    occupied = {}

    for assignment in existing:
        allocation = assignment.room_allocation

        if allocation is not None:
            if allocation.exam_schedule_id != schedule.id:
                return {
                    "status": "failed",
                    "message":
                    "An assignment is linked to a room from another exam.",
                    "assignments": existing,
                }

            occupied[allocation.id] = (
                occupied.get(allocation.id, 0) + 1
            )

    # Create the list of unoccupied room positions.
    remaining_slots = []

    for allocation in allocations:
        required_for_room = (
            2 if allocation.room.room_type == Room.HALL else 1
        )

        already_assigned = occupied.get(allocation.id, 0)

        if already_assigned > required_for_room:
            return {
                "status": "failed",
                "message":
                f"Too many invigilators assigned to {allocation.room.name}.",
                "assignments": existing,
            }

        remaining_slots.extend(
            [allocation] * (required_for_room - already_assigned)
        )

    # Link any existing unlinked assignments to available room positions.
    unlinked = [
        assignment
        for assignment in existing
        if assignment.room_allocation_id is None
    ]
    # Prepare room links, but do not save them yet.
    unlinked_allocations = remaining_slots[:len(unlinked)]

    remaining_slots = remaining_slots[len(unlinked):]

    # existing_count = len(existing)

    assigned_staff_ids = [
        assignment.staff_id for assignment in existing
    ]

    # Get eligible staff who are available for this schedule.
    candidates = (
        available_staff(schedule)
        .exclude(id__in=assigned_staff_ids)
        .annotate(
            assignment_count=Count("invigilationassignment")
        )
        .order_by("assignment_count", "id")
    )

    selected_staff = list(candidates[:len(remaining_slots)])

    if len(selected_staff) < len(remaining_slots):
        return {
            "status": "failed",
            "message": (
                f"Not enough eligible staff. Required "
                f"{len(remaining_slots)} additional invigilators, "
                f"but only {len(selected_staff)} are available."
            ),
            "assignments": [],
        }
    # Save prepared room links only after availability validation succeeds.
    for assignment, allocation in zip(
        unlinked,
        unlinked_allocations,
    ):
        assignment.room_allocation = allocation
        assignment.save(update_fields=["room_allocation"])

    # If no additional invigilators were needed, finish successfully.
    if not remaining_slots:
        return {
            "status": "skipped",
            "message": "The exam already has enough invigilators.",
            "assignments": existing,
        }

    # Create each assignment with its specific room allocation.
    assignments = [
        InvigilationAssignment(
            exam_schedule=schedule,
            staff=staff,
            room_allocation=allocation,
            is_auto=True,
        )
        for staff, allocation in zip(
            selected_staff, remaining_slots
        )
    ]

    created = InvigilationAssignment.objects.bulk_create(assignments)

    return {
        "status": "success",
        "message": f"Assigned {len(created)} additional invigilators.",
        "assignments": existing + created,
    }


# -----------------------------
# BATCH ASSIGNMENT
# -----------------------------
def assign_all_invigilators(exam_schedules):
    results = []

    for schedule in exam_schedules:
        try:
            result = assign_invigilators(schedule)
        except Exception as exc:
            result = {
                "status": "failed",
                "message": str(exc),
                "assignments": [],
            }

        results.append({
            "schedule": schedule,
            **result,
        })

    return results
