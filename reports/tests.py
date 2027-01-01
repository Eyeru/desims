from datetime import date, time

from django.test import TestCase
import tempfile
from pathlib import Path

from PyPDF2 import PdfReader

from reports.services import generate_invigilation_pdf
from academics.models import AcademicYear, ExamSession
from allocations.models import ExamRoomAllocation
from courses.models import Course
from exams.models import Exam
from invigilation.models import InvigilationAssignment
from rooms.models import Room
from scheduling.models import ExamSchedule
from staff.models import Staff

from reports.services_excel import export_full_timetable


class ExportFullTimetableTests(TestCase):

    def setUp(self):
        self.academic_year = AcademicYear.objects.create(
            name="2026/2027",
            is_active=True,
        )

        self.course = Course.objects.create(
            code="CS301",
            title="Database Systems",
            year_level=3,
            semester=1,
            program_type=Course.REGULAR,
        )

        self.exam = Exam.objects.create(
            academic_year=self.academic_year,
            course=self.course,
            semester=1,
            total_students=40,
        )

        self.session = ExamSession.objects.create(
            name=ExamSession.MORNING,
            start_time=time(8, 0),
            end_time=time(11, 0),
        )

        self.schedule = ExamSchedule.objects.create(
            exam=self.exam,
            date=date(2027, 1, 15),
            session=self.session,
            is_final=True,
        )

        self.room = Room.objects.create(
            name="Room 101",
            building="Main Building",
            physical_capacity=50,
            exam_capacity=40,
            room_type=Room.CLASSROOM,
        )

        self.allocation = ExamRoomAllocation.objects.create(
            exam_schedule=self.schedule,
            room=self.room,
            allocated_students=40,
        )

        self.staff = Staff.objects.create(
            first_name="Abebe",
            last_name="Kebede",
            email="abebe@example.com",
            staff_type=Staff.INSTRUCTOR,
        )

    def test_export_contains_schedule_room_and_invigilation_data(self):
        InvigilationAssignment.objects.create(
            exam_schedule=self.schedule,
            staff=self.staff,
            room_allocation=self.allocation,
        )

        workbook = export_full_timetable()

        timetable = workbook["Exam Timetable"]
        room_sheet = workbook["Room Allocation"]
        invigilation = workbook["Invigilation"]

        self.assertEqual(
            tuple(cell.value for cell in timetable[2]),
            ("CS301", "2027-01-15", "MORNING", "FINAL"),
        )

        self.assertEqual(
            tuple(cell.value for cell in room_sheet[2]),
            ("CS301", "Room 101", 40),
        )

        self.assertEqual(
            tuple(cell.value for cell in invigilation[2]),
            ("CS301", "Room 101", "Abebe Kebede"),
        )

    def test_export_handles_invigilator_without_room_allocation(self):
        InvigilationAssignment.objects.create(
            exam_schedule=self.schedule,
            staff=self.staff,
            room_allocation=None,
        )

        workbook = export_full_timetable()
        invigilation = workbook["Invigilation"]

        self.assertEqual(
            tuple(cell.value for cell in invigilation[2]),
            ("CS301", "Not allocated", "Abebe Kebede"),
        )

    def test_pdf_contains_exam_room_and_invigilator_details(self):
        InvigilationAssignment.objects.create(
            exam_schedule=self.schedule,
            staff=self.staff,
            room_allocation=self.allocation,
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            pdf_path = Path(temp_dir) / "invigilation.pdf"

            generate_invigilation_pdf(self.schedule, str(pdf_path))

            self.assertTrue(pdf_path.exists())

            reader = PdfReader(str(pdf_path))
            pdf_text = "\n".join(
                page.extract_text() or ""
                for page in reader.pages
            )

            self.assertIn("EXAM INVIGILATION SHEET", pdf_text)
            self.assertIn("Database Systems", pdf_text)
            self.assertIn("Room 101", pdf_text)
            self.assertIn("Abebe Kebede", pdf_text)


    def test_pdf_shows_room_without_assigned_invigilators(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            pdf_path = Path(temp_dir) / "invigilation.pdf"

            generate_invigilation_pdf(self.schedule, str(pdf_path))

            reader = PdfReader(str(pdf_path))
            pdf_text = "\n".join(
                page.extract_text() or ""
                for page in reader.pages
            )

            self.assertIn("Room 101", pdf_text)
            self.assertIn("No invigilators assigned", pdf_text)
