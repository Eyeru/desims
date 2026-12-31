from django.test import TestCase

from staff.models import Staff
from datetime import date, time
from rooms.models import Room
from allocations.models import ExamRoomAllocation
from courses.models import Course
from academics.models import AcademicYear, ExamSession
from semester_setup.models import SemesterPlan
from exams.models import Exam
from scheduling.models import ExamSchedule
from invigilation.models import InvigilationAssignment
from invigilation.services import (
    eligible_staff,
    available_staff,
    assign_invigilators,
)


class EligibleStaffTests(TestCase):

    def test_regular_exam_includes_all_active_instructors(self):
        regular_instructor = Staff.objects.create(
            first_name="John",
            last_name="Regular",
            email="john@example.com",
            staff_type=Staff.INSTRUCTOR,
            program_type=Staff.REGULAR,
        )

        extension_instructor = Staff.objects.create(
            first_name="Mary",
            last_name="Extension",
            email="mary@example.com",
            staff_type=Staff.INSTRUCTOR,
            program_type=Staff.EXTENSION,
        )

        technical_assistant = Staff.objects.create(
            first_name="David",
            last_name="Assistant",
            email="david@example.com",
            staff_type=Staff.TECHNICAL_ASSISTANT,
        )

        inactive_instructor = Staff.objects.create(
            first_name="Sarah",
            last_name="Inactive",
            email="sarah@example.com",
            staff_type=Staff.INSTRUCTOR,
            is_active=False,
        )

        result = eligible_staff(Staff.REGULAR)

        self.assertSetEqual(
            set(result.values_list("id", flat=True)),
            {regular_instructor.id, extension_instructor.id},
        )

    def test_extension_exam_includes_only_extension_and_both_instructors(self):
        extension_instructor = Staff.objects.create(
            first_name="John",
            last_name="Extension",
            email="extension@example.com",
            staff_type=Staff.INSTRUCTOR,
            program_type=Staff.EXTENSION,
        )

        both_instructor = Staff.objects.create(
            first_name="Mary",
            last_name="Both",
            email="both@example.com",
            staff_type=Staff.INSTRUCTOR,
            program_type=Staff.BOTH,
        )

        regular_instructor = Staff.objects.create(
            first_name="David",
            last_name="Regular",
            email="regular@example.com",
            staff_type=Staff.INSTRUCTOR,
            program_type=Staff.REGULAR,
        )

        result = eligible_staff(Staff.EXTENSION)

        self.assertSetEqual(
            set(result.values_list("id", flat=True)),
            {extension_instructor.id, both_instructor.id},
        )

    def test_inactive_instructors_are_excluded(self):
        Staff.objects.create(
            first_name="John",
            last_name="Inactive",
            email="inactive@example.com",
            staff_type=Staff.INSTRUCTOR,
            program_type=Staff.BOTH,
            is_active=False,
        )

        result = eligible_staff(Staff.REGULAR)

        self.assertEqual(result.count(), 0)


class AvailableStaffTests(TestCase):

    def setUp(self):
        self.academic_year = AcademicYear.objects.create(
            name="2026/2027"
        )

        self.morning = ExamSession.objects.create(
            name=ExamSession.MORNING,
            start_time=time(8, 0),
            end_time=time(11, 0),
        )

        self.plan = SemesterPlan.objects.create(
            academic_year=self.academic_year,
            year_level=1,
            semester=1,
            program_type=SemesterPlan.REGULAR,
            student_count=30,
            start_date=date(2026, 12, 1),
            end_date=date(2026, 12, 30),
        )

        self.staff_busy = Staff.objects.create(
            first_name="John",
            last_name="Busy",
            email="busy@example.com",
            staff_type=Staff.INSTRUCTOR,
            program_type=Staff.BOTH,
        )

        self.staff_available = Staff.objects.create(
            first_name="Mary",
            last_name="Available",
            email="available@example.com",
            staff_type=Staff.INSTRUCTOR,
            program_type=Staff.BOTH,
        )

    def create_schedule(self, code, exam_date, session=None):
        course = Course.objects.create(
            code=code,
            title=f"Course {code}",
            year_level=1,
            semester=1,
            program_type=Course.REGULAR,
        )

        exam = Exam.objects.create(
            academic_year=self.academic_year,
            course=course,
            semester=1,
        )

        return ExamSchedule.objects.create(
            plan=self.plan,
            exam=exam,
            date=exam_date,
            session=session or self.morning,
        )

    def test_excludes_staff_assigned_to_another_exam_in_same_session(self):
        other_schedule = self.create_schedule(
            "CS101",
            date(2026, 12, 10),
        )

        target_schedule = self.create_schedule(
            "CS102",
            date(2026, 12, 10),
        )

        InvigilationAssignment.objects.create(
            exam_schedule=other_schedule,
            staff=self.staff_busy,
        )

        result = available_staff(target_schedule)

        available_ids = set(result.values_list("id", flat=True))

        self.assertNotIn(self.staff_busy.id, available_ids)
        self.assertIn(self.staff_available.id, available_ids)

    def test_excludes_staff_with_two_assignments_that_day(self):
        afternoon = ExamSession.objects.create(
            name=ExamSession.AFTERNOON,
            start_time=time(14, 0),
            end_time=time(17, 0),
        )

        first_schedule = self.create_schedule(
            "CS103", date(2026, 12, 10), afternoon
        )

        second_schedule = self.create_schedule(
            "CS104", date(2026, 12, 10), afternoon
        )

        target_schedule = self.create_schedule(
            "CS105", date(2026, 12, 10)
        )

        InvigilationAssignment.objects.create(
            exam_schedule=first_schedule,
            staff=self.staff_busy,
        )

        InvigilationAssignment.objects.create(
            exam_schedule=second_schedule,
            staff=self.staff_busy,
        )

        result = available_staff(target_schedule)

        available_ids = set(result.values_list("id", flat=True))

        self.assertNotIn(self.staff_busy.id, available_ids)
        self.assertIn(self.staff_available.id, available_ids)

    def test_staff_with_one_assignment_remains_available(self):
        afternoon = ExamSession.objects.create(
            name=ExamSession.AFTERNOON,
            start_time=time(14, 0),
            end_time=time(17, 0),
        )

        other_schedule = self.create_schedule(
            "CS106",
            date(2026, 12, 10),
            afternoon,
        )

        target_schedule = self.create_schedule(
            "CS107",
            date(2026, 12, 10),
        )

        InvigilationAssignment.objects.create(
            exam_schedule=other_schedule,
            staff=self.staff_busy,
        )

        result = available_staff(target_schedule)

        available_ids = set(result.values_list("id", flat=True))

        self.assertIn(self.staff_busy.id, available_ids)
        self.assertIn(self.staff_available.id, available_ids)

    def test_extension_schedule_only_returns_eligible_instructors(self):
        self.plan.program_type = SemesterPlan.EXTENSION
        self.plan.save(update_fields=["program_type"])

        extension_staff = Staff.objects.create(
            first_name="Sara",
            last_name="Extension",
            email="sara@example.com",
            staff_type=Staff.INSTRUCTOR,
            program_type=Staff.EXTENSION,
        )

        regular_staff = Staff.objects.create(
            first_name="David",
            last_name="Regular",
            email="david@example.com",
            staff_type=Staff.INSTRUCTOR,
            program_type=Staff.REGULAR,
        )

        both_staff = Staff.objects.create(
            first_name="Mary",
            last_name="Both",
            email="mary.both@example.com",
            staff_type=Staff.INSTRUCTOR,
            program_type=Staff.BOTH,
        )

        target_schedule = self.create_schedule(
            "CS108",
            date(2026, 12, 11),
        )

        result = available_staff(target_schedule)

        available_ids = set(result.values_list("id", flat=True))

        self.assertSetEqual(
            available_ids,
            {
                self.staff_busy.id,
                self.staff_available.id,
                extension_staff.id,
                both_staff.id,
            },
        )

    def test_assigns_one_invigilator_to_a_classroom(self):
        self.plan.is_active = True
        self.plan.save(update_fields=["is_active"])

        schedule = self.create_schedule(
            "CS109",
            date(2026, 12, 12),
        )

        classroom = Room.objects.create(
            name="Room 101",
            building="Block A",
            physical_capacity=60,
            exam_capacity=50,
            room_type=Room.CLASSROOM,
        )

        allocation = ExamRoomAllocation.objects.create(
            exam_schedule=schedule,
            room=classroom,
            allocated_students=30,
        )

        result = assign_invigilators(schedule)

        self.assertEqual(result["status"], "success")
        self.assertEqual(len(result["assignments"]), 1)

        assignment = result["assignments"][0]

        self.assertEqual(assignment.exam_schedule, schedule)
        self.assertEqual(assignment.room_allocation, allocation)
        self.assertTrue(assignment.is_auto)

    def test_assigns_two_invigilators_to_a_hall(self):
        self.plan.is_active = True
        self.plan.save(update_fields=["is_active"])

        schedule = self.create_schedule(
            "CS110",
            date(2026, 12, 13),
        )

        hall = Room.objects.create(
            name="Main Hall",
            building="Block B",
            physical_capacity=300,
            exam_capacity=250,
            room_type=Room.HALL,
        )

        allocation = ExamRoomAllocation.objects.create(
            exam_schedule=schedule,
            room=hall,
            allocated_students=200,
        )

        result = assign_invigilators(schedule)

        self.assertEqual(result["status"], "success")
        self.assertEqual(len(result["assignments"]), 2)

        for assignment in result["assignments"]:
            self.assertEqual(assignment.exam_schedule, schedule)
            self.assertEqual(assignment.room_allocation, allocation)
            self.assertTrue(assignment.is_auto)

        assigned_staff_ids = {
            assignment.staff_id
            for assignment in result["assignments"]
        }

        self.assertEqual(len(assigned_staff_ids), 2)

    def test_does_not_partially_assign_when_staff_is_insufficient(self):
        self.plan.is_active = True
        self.plan.save(update_fields=["is_active"])

        schedule = self.create_schedule(
            "CS111",
            date(2026, 12, 14),
        )

        hall = Room.objects.create(
            name="Main Hall",
            building="Block B",
            physical_capacity=300,
            exam_capacity=250,
            room_type=Room.HALL,
        )

        ExamRoomAllocation.objects.create(
            exam_schedule=schedule,
            room=hall,
            allocated_students=200,
        )

        self.staff_available.is_active = False
        self.staff_available.save(update_fields=["is_active"])

        result = assign_invigilators(schedule)

        self.assertEqual(result["status"], "failed")
        self.assertEqual(
            InvigilationAssignment.objects.filter(
                exam_schedule=schedule
            ).count(),
            0,
        )

    def test_preserves_existing_valid_assignment(self):
        self.plan.is_active = True
        self.plan.save(update_fields=["is_active"])

        schedule = self.create_schedule(
            "CS112",
            date(2026, 12, 15),
        )

        classroom = Room.objects.create(
            name="Room 102",
            building="Block A",
            physical_capacity=60,
            exam_capacity=50,
            room_type=Room.CLASSROOM,
        )

        allocation = ExamRoomAllocation.objects.create(
            exam_schedule=schedule,
            room=classroom,
            allocated_students=30,
        )

        existing_assignment = InvigilationAssignment.objects.create(
            exam_schedule=schedule,
            room_allocation=allocation,
            staff=self.staff_available,
            is_auto=False,
        )

        result = assign_invigilators(schedule)

        self.assertEqual(result["status"], "skipped")
        self.assertEqual(len(result["assignments"]), 1)

        self.assertEqual(
            result["assignments"][0].id,
            existing_assignment.id,
        )

        self.assertFalse(result["assignments"][0].is_auto)

    def test_does_not_assign_same_staff_twice_to_same_exam(self):
        self.plan.is_active = True
        self.plan.save(update_fields=["is_active"])

        schedule = self.create_schedule(
            "CS113",
            date(2026, 12, 16),
        )

        hall = Room.objects.create(
            name="Main Hall",
            building="Block B",
            physical_capacity=300,
            exam_capacity=250,
            room_type=Room.HALL,
        )

        allocation = ExamRoomAllocation.objects.create(
            exam_schedule=schedule,
            room=hall,
            allocated_students=200,
        )

        existing_assignment = InvigilationAssignment.objects.create(
            exam_schedule=schedule,
            room_allocation=allocation,
            staff=self.staff_available,
            is_auto=False,
        )

        result = assign_invigilators(schedule)

        self.assertEqual(result["status"], "success")
        self.assertEqual(len(result["assignments"]), 2)

        assigned_staff_ids = {
            assignment.staff_id
            for assignment in result["assignments"]
        }

        self.assertEqual(len(assigned_staff_ids), 2)
        self.assertIn(self.staff_available.id, assigned_staff_ids)
        self.assertEqual(
            InvigilationAssignment.objects.filter(
                exam_schedule=schedule,
                staff=self.staff_available,
            ).count(),
            1,
        )

    def test_assigns_staff_with_fewer_existing_assignments_first(self):
        self.plan.is_active = True
        self.plan.save(update_fields=["is_active"])

        previous_schedule = self.create_schedule(
            "CS114",
            date(2026, 12, 17),
        )

        current_schedule = self.create_schedule(
            "CS115",
            date(2026, 12, 18),
        )

        previous_room = Room.objects.create(
            name="Room 103",
            building="Block A",
            physical_capacity=60,
            exam_capacity=50,
            room_type=Room.CLASSROOM,
        )

        previous_allocation = ExamRoomAllocation.objects.create(
            exam_schedule=previous_schedule,
            room=previous_room,
            allocated_students=30,
        )

        InvigilationAssignment.objects.create(
            exam_schedule=previous_schedule,
            room_allocation=previous_allocation,
            staff=self.staff_busy,
        )

        current_room = Room.objects.create(
            name="Room 104",
            building="Block A",
            physical_capacity=60,
            exam_capacity=50,
            room_type=Room.CLASSROOM,
        )

        ExamRoomAllocation.objects.create(
            exam_schedule=current_schedule,
            room=current_room,
            allocated_students=30,
        )

        result = assign_invigilators(current_schedule)

        self.assertEqual(result["status"], "success")
        self.assertEqual(len(result["assignments"]), 1)

        self.assertEqual(
            result["assignments"][0].staff,
            self.staff_available,
        )

    def test_assigns_correct_number_of_invigilators_across_multiple_rooms(
        self,
    ):
        self.plan.is_active = True
        self.plan.save(update_fields=["is_active"])

        schedule = self.create_schedule(
            "CS116",
            date(2026, 12, 19),
        )

        classroom = Room.objects.create(
            name="Room 105",
            building="Block A",
            physical_capacity=60,
            exam_capacity=50,
            room_type=Room.CLASSROOM,
        )

        hall = Room.objects.create(
            name="Main Hall",
            building="Block B",
            physical_capacity=300,
            exam_capacity=250,
            room_type=Room.HALL,
        )

        classroom_allocation = ExamRoomAllocation.objects.create(
            exam_schedule=schedule,
            room=classroom,
            allocated_students=40,
        )

        hall_allocation = ExamRoomAllocation.objects.create(
            exam_schedule=schedule,
            room=hall,
            allocated_students=200,
        )

        Staff.objects.create(
            first_name="David",
            last_name="Third",
            email="third@example.com",
            staff_type=Staff.INSTRUCTOR,
            program_type=Staff.BOTH,
        )

        result = assign_invigilators(schedule)

        self.assertEqual(result["status"], "success")
        self.assertEqual(len(result["assignments"]), 3)

        classroom_assignments = [
            assignment
            for assignment in result["assignments"]
            if assignment.room_allocation == classroom_allocation
        ]

        hall_assignments = [
            assignment
            for assignment in result["assignments"]
            if assignment.room_allocation == hall_allocation
        ]

        self.assertEqual(len(classroom_assignments), 1)
        self.assertEqual(len(hall_assignments), 2)

    def test_rejects_existing_assignment_for_inactive_staff(self):
        self.plan.is_active = True
        self.plan.save(update_fields=["is_active"])

        schedule = self.create_schedule(
            "CS117",
            date(2026, 12, 20),
        )

        classroom = Room.objects.create(
            name="Room 106",
            building="Block A",
            physical_capacity=60,
            exam_capacity=50,
            room_type=Room.CLASSROOM,
        )

        allocation = ExamRoomAllocation.objects.create(
            exam_schedule=schedule,
            room=classroom,
            allocated_students=30,
        )

        self.staff_available.is_active = False
        self.staff_available.save(update_fields=["is_active"])

        InvigilationAssignment.objects.create(
            exam_schedule=schedule,
            room_allocation=allocation,
            staff=self.staff_available,
            is_auto=False,
        )

        result = assign_invigilators(schedule)

        self.assertEqual(result["status"], "failed")

        self.assertEqual(
            InvigilationAssignment.objects.filter(
                exam_schedule=schedule
            ).count(),
            1,
        )

    def test_rejects_regular_only_staff_assigned_to_extension_exam(self):
        self.plan.program_type = SemesterPlan.EXTENSION
        self.plan.is_active = True
        self.plan.save(update_fields=["program_type", "is_active"])

        schedule = self.create_schedule(
            "CS118",
            date(2026, 12, 21),
        )

        classroom = Room.objects.create(
            name="Room 107",
            building="Block A",
            physical_capacity=60,
            exam_capacity=50,
            room_type=Room.CLASSROOM,
        )

        allocation = ExamRoomAllocation.objects.create(
            exam_schedule=schedule,
            room=classroom,
            allocated_students=30,
        )

        regular_staff = Staff.objects.create(
            first_name="Daniel",
            last_name="Regular",
            email="daniel.regular@example.com",
            staff_type=Staff.INSTRUCTOR,
            program_type=Staff.REGULAR,
        )

        InvigilationAssignment.objects.create(
            exam_schedule=schedule,
            room_allocation=allocation,
            staff=regular_staff,
            is_auto=False,
        )

        result = assign_invigilators(schedule)

        self.assertEqual(result["status"], "failed")

        self.assertEqual(
            InvigilationAssignment.objects.filter(
                exam_schedule=schedule
            ).count(),
            1,
        )

    def test_rejects_existing_assignment_during_another_exam_same_session(self):
        self.plan.is_active = True
        self.plan.save(update_fields=["is_active"])

        previous_schedule = self.create_schedule(
            "CS119",
            date(2026, 12, 22),
        )

        current_schedule = self.create_schedule(
            "CS120",
            date(2026, 12, 22),
        )

        previous_room = Room.objects.create(
            name="Room 108",
            building="Block A",
            physical_capacity=60,
            exam_capacity=50,
            room_type=Room.CLASSROOM,
        )

        previous_allocation = ExamRoomAllocation.objects.create(
            exam_schedule=previous_schedule,
            room=previous_room,
            allocated_students=30,
        )

        InvigilationAssignment.objects.create(
            exam_schedule=previous_schedule,
            room_allocation=previous_allocation,
            staff=self.staff_available,
            is_auto=False,
        )

        current_room = Room.objects.create(
            name="Room 109",
            building="Block A",
            physical_capacity=60,
            exam_capacity=50,
            room_type=Room.CLASSROOM,
        )

        current_allocation = ExamRoomAllocation.objects.create(
            exam_schedule=current_schedule,
            room=current_room,
            allocated_students=30,
        )

        InvigilationAssignment.objects.create(
            exam_schedule=current_schedule,
            room_allocation=current_allocation,
            staff=self.staff_available,
            is_auto=False,
        )

        result = assign_invigilators(current_schedule)

        self.assertEqual(result["status"], "failed")

    def test_rejects_existing_assignment_when_staff_exceeds_daily_limit(self):
        self.plan.is_active = True
        self.plan.save(update_fields=["is_active"])

        exam_date = date(2026, 12, 23)

        previous_schedule_1 = self.create_schedule(
            "CS121",
            exam_date,
        )

        previous_schedule_2 = self.create_schedule(
            "CS122",
            exam_date,
        )

        current_schedule = self.create_schedule(
            "CS123",
            exam_date,
        )

        for index, schedule in enumerate(
            [previous_schedule_1, previous_schedule_2, current_schedule],
            start=1,
        ):
            room = Room.objects.create(
                name=f"Room {110 + index}",
                building="Block A",
                physical_capacity=60,
                exam_capacity=50,
                room_type=Room.CLASSROOM,
            )

            allocation = ExamRoomAllocation.objects.create(
                exam_schedule=schedule,
                room=room,
                allocated_students=30,
            )

            if schedule != current_schedule:
                InvigilationAssignment.objects.create(
                    exam_schedule=schedule,
                    room_allocation=allocation,
                    staff=self.staff_available,
                    is_auto=False,
                )
            else:
                current_allocation = allocation

        InvigilationAssignment.objects.create(
            exam_schedule=current_schedule,
            room_allocation=current_allocation,
            staff=self.staff_available,
            is_auto=False,
        )

        result = assign_invigilators(current_schedule)

        self.assertEqual(result["status"], "failed")

    def test_rejects_assignment_linked_to_another_exam_room(self):
        self.plan.is_active = True
        self.plan.save(update_fields=["is_active"])

        previous_schedule = self.create_schedule(
            "CS124",
            date(2026, 12, 24),
        )

        current_schedule = self.create_schedule(
            "CS125",
            date(2026, 12, 25),
        )

        room = Room.objects.create(
            name="Room 115",
            building="Block A",
            physical_capacity=60,
            exam_capacity=50,
            room_type=Room.CLASSROOM,
        )

        previous_allocation = ExamRoomAllocation.objects.create(
            exam_schedule=previous_schedule,
            room=room,
            allocated_students=30,
        )

        current_room = Room.objects.create(
            name="Room 116",
            building="Block A",
            physical_capacity=60,
            exam_capacity=50,
            room_type=Room.CLASSROOM,
        )

        ExamRoomAllocation.objects.create(
            exam_schedule=current_schedule,
            room=current_room,
            allocated_students=30,
        )

        InvigilationAssignment.objects.create(
            exam_schedule=current_schedule,
            room_allocation=previous_allocation,
            staff=self.staff_available,
            is_auto=False,
        )

        result = assign_invigilators(current_schedule)

        self.assertEqual(result["status"], "failed")
        self.assertIn(
            "another exam",
            result["message"],
        )

    def test_rejects_too_many_invigilators_assigned_to_classroom(self):
        self.plan.is_active = True
        self.plan.save(update_fields=["is_active"])

        schedule = self.create_schedule(
            "CS126",
            date(2026, 12, 26),
        )

        classroom = Room.objects.create(
            name="Room 117",
            building="Block A",
            physical_capacity=60,
            exam_capacity=50,
            room_type=Room.CLASSROOM,
        )

        allocation = ExamRoomAllocation.objects.create(
            exam_schedule=schedule,
            room=classroom,
            allocated_students=30,
        )

        InvigilationAssignment.objects.create(
            exam_schedule=schedule,
            room_allocation=allocation,
            staff=self.staff_busy,
        )

        InvigilationAssignment.objects.create(
            exam_schedule=schedule,
            room_allocation=allocation,
            staff=self.staff_available,
        )

        result = assign_invigilators(schedule)

        self.assertEqual(result["status"], "failed")
        self.assertIn(
            "Existing assignments exceed the required number",
            result["message"],
            )

    def test_rejects_too_many_invigilators_assigned_to_hall(self):
        self.plan.is_active = True
        self.plan.save(update_fields=["is_active"])

        schedule = self.create_schedule(
            "CS127",
            date(2026, 12, 27),
        )

        hall_one = Room.objects.create(
            name="Main Hall",
            building="Block A",
            physical_capacity=200,
            exam_capacity=180,
            room_type=Room.HALL,
        )

        hall_two = Room.objects.create(
            name="Second Hall",
            building="Block B",
            physical_capacity=200,
            exam_capacity=180,
            room_type=Room.HALL,
        )

        allocation_one = ExamRoomAllocation.objects.create(
            exam_schedule=schedule,
            room=hall_one,
            allocated_students=100,
        )

        ExamRoomAllocation.objects.create(
            exam_schedule=schedule,
            room=hall_two,
            allocated_students=100,
        )

        third_staff = Staff.objects.create(
            first_name="David",
            last_name="Third",
            email="third@example.com",
            staff_type=Staff.INSTRUCTOR,
            program_type=Staff.BOTH,
        )

        for staff in [
            self.staff_busy,
            self.staff_available,
            third_staff,
        ]:
            InvigilationAssignment.objects.create(
                exam_schedule=schedule,
                room_allocation=allocation_one,
                staff=staff,
            )

        result = assign_invigilators(schedule)

        self.assertEqual(result["status"], "failed")
        self.assertIn("Too many invigilators", result["message"])
        self.assertIn("Main Hall", result["message"])

    def test_rejects_assignment_for_inactive_semester_plan(self):
        self.plan.is_active = False
        self.plan.save(update_fields=["is_active"])

        schedule = self.create_schedule(
            "CS128",
            date(2026, 12, 28),
        )

        classroom = Room.objects.create(
            name="Room 118",
            building="Block A",
            physical_capacity=60,
            exam_capacity=50,
            room_type=Room.CLASSROOM,
        )

        ExamRoomAllocation.objects.create(
            exam_schedule=schedule,
            room=classroom,
            allocated_students=30,
        )

        result = assign_invigilators(schedule)

        self.assertEqual(result["status"], "failed")
        self.assertEqual(
            result["message"],
            "The semester plan is not active.",
        )
        self.assertEqual(result["assignments"], [])

    def test_rejects_assignment_when_schedule_has_no_plan(self):
        schedule = self.create_schedule(
            "CS129",
            date(2026, 12, 29),
        )

        schedule.plan = None
        schedule.save(update_fields=["plan"])

        result = assign_invigilators(schedule)

        self.assertEqual(result["status"], "failed")
        self.assertEqual(
            result["message"],
            "This exam schedule has no semester plan.",
        )
        self.assertEqual(result["assignments"], [])

    def test_rejects_assignment_when_no_room_allocations_exist(self):
        self.plan.is_active = True
        self.plan.save(update_fields=["is_active"])

        schedule = self.create_schedule(
            "CS130",
            date(2026, 12, 30),
        )

        result = assign_invigilators(schedule)

        self.assertEqual(result["status"], "failed")
        self.assertEqual(
            result["message"],
            "No room allocations found for this exam.",
        )
        self.assertEqual(result["assignments"], [])

    def test_preserves_existing_assignment_when_additional_staff_insufficient(
        self,
    ):
        self.plan.is_active = True
        self.plan.save(update_fields=["is_active"])

        schedule = self.create_schedule(
            "CS131",
            date(2026, 12, 30),
        )

        hall = Room.objects.create(
            name="Main Hall",
            building="Block A",
            physical_capacity=200,
            exam_capacity=180,
            room_type=Room.HALL,
        )

        allocation = ExamRoomAllocation.objects.create(
            exam_schedule=schedule,
            room=hall,
            allocated_students=100,
        )

        existing_assignment = InvigilationAssignment.objects.create(
            exam_schedule=schedule,
            staff=self.staff_available,
            is_auto=False,
        )

        self.staff_busy.is_active = False
        self.staff_busy.save(update_fields=["is_active"])

        result = assign_invigilators(schedule)

        self.assertEqual(result["status"], "failed")

        existing_assignment.refresh_from_db()

        self.assertIsNone(existing_assignment.room_allocation)
        self.assertFalse(existing_assignment.is_auto)

        self.assertEqual(
            InvigilationAssignment.objects.filter(
                exam_schedule=schedule
            ).count(),
            1,
        )
