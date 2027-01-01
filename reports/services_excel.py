from openpyxl import Workbook
from scheduling.models import ExamSchedule


def export_full_timetable():
    wb = Workbook()

    # Sheet 1: Exam Schedule
    ws1 = wb.active
    ws1.title = "Exam Timetable"

    ws1.append(["Course", "Date", "Session", "Status"])

    schedules = ExamSchedule.objects.select_related("exam__course", "session")

    for schedule in schedules:
        ws1.append([
            schedule.exam.course.code,
            str(schedule.date),
            schedule.session.name,
            "FINAL" if schedule.is_final else "DRAFT"
        ])

    # Sheet 2: Room Allocation
    ws2 = wb.create_sheet("Room Allocation")
    ws2.append(["Course", "Room", "Students"])

    for schedule in schedules:
        allocations = schedule.room_allocations.select_related("room").all()

        for allocation in allocations:
            ws2.append([
                schedule.exam.course.code,
                allocation.room.name,
                allocation.allocated_students
            ])

    # Sheet 3: Invigilation
    ws3 = wb.create_sheet("Invigilation")
    ws3.append(["Course", "Room", "Staff"])

    for schedule in schedules:
        assignments = schedule.invigilationassignment_set.select_related(
            "staff",
            "room_allocation__room",
        ).all()

        for assignment in assignments:
            room_name = (
                assignment.room_allocation.room.name
                if assignment.room_allocation_id
                else "Not allocated"
            )

            ws3.append([
                schedule.exam.course.code,
                room_name,
                f"{assignment.staff.first_name} "
                f"{assignment.staff.last_name}",
            ])

    return wb
