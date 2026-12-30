from django.test import TestCase

from staff.models import Staff
from invigilation.services import eligible_staff
from datetime import date, time

from courses.models import Course
from academics.models import AcademicYear, ExamSession
from semester_setup.models import SemesterPlan
from exams.models import Exam
from scheduling.models import ExamSchedule
from invigilation.models import InvigilationAssignment
from invigilation.services import available_staff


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