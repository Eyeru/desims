
from datetime import date, time

from django.test import SimpleTestCase, TestCase

from academics.models import AcademicYear, ExamSession
from courses.models import Course
from exams.models import Exam
from scheduling.models import ExamSchedule
from allocations.models import ExamRoomAllocation
from rooms.models import Room
from allocations.services import (
    _find_best_combination,
    _select_rooms,
    allocate_exam_rooms,
    RoomAllocationError,
)


class RoomSelectionTests(SimpleTestCase):

    def make_room(
        self,
        name,
        capacity,
        room_type,
        building="A",
        room_id=1,
    ):
        return Room(
            id=room_id,
            name=name,
            building=building,
            exam_capacity=capacity,
            room_type=room_type,
        )

    def test_classrooms_are_preferred(self):
        classrooms = [
            self.make_room("C1", 40, Room.CLASSROOM, room_id=1),
            self.make_room("C2", 40, Room.CLASSROOM, room_id=2),
        ]

        halls = [
            self.make_room("H1", 100, Room.HALL, room_id=3),
        ]

        selected, allocation_type = _select_rooms(
            classrooms + halls, 70
        )

        self.assertEqual(allocation_type, "CLASSROOMS")
        self.assertEqual(len(selected), 2)

    def test_halls_are_selected_when_classrooms_are_insufficient(self):
        rooms = [
            self.make_room("C1", 30, Room.CLASSROOM, room_id=1),
            self.make_room("H1", 80, Room.HALL, room_id=2),
        ]

        selected, allocation_type = _select_rooms(rooms, 70)

        self.assertEqual(allocation_type, "HALLS")
        self.assertEqual([room.name for room in selected], ["H1"])

    def test_mixed_rooms_are_selected_when_neither_type_is_sufficient(self):
        rooms = [
            self.make_room("C1", 40, Room.CLASSROOM, room_id=1),
            self.make_room("H1", 50, Room.HALL, room_id=2),
        ]

        selected, allocation_type = _select_rooms(rooms, 80)

        self.assertEqual(allocation_type, "MIXED")
        self.assertEqual(len(selected), 2)

    def test_minimum_number_of_rooms_is_selected(self):
        rooms = [
            self.make_room("R1", 40, Room.CLASSROOM, room_id=1),
            self.make_room("R2", 60, Room.CLASSROOM, room_id=2),
            self.make_room("R3", 100, Room.CLASSROOM, room_id=3),
        ]

        selected = _find_best_combination(rooms, 90)

        self.assertEqual(len(selected), 1)
        self.assertEqual(selected[0].name, "R3")

    def test_least_unused_capacity_wins(self):
        rooms = [
            self.make_room("R1", 60, Room.CLASSROOM, room_id=1),
            self.make_room("R2", 50, Room.CLASSROOM, room_id=2),
            self.make_room("R3", 50, Room.CLASSROOM, room_id=3),
        ]

        selected = _find_best_combination(rooms, 100)

        self.assertEqual(
            {room.name for room in selected},
            {"R2", "R3"},
        )

    def test_returns_none_when_capacity_is_insufficient(self):
        rooms = [
            self.make_room("R1", 30, Room.CLASSROOM, room_id=1),
            self.make_room("R2", 40, Room.CLASSROOM, room_id=2),
        ]

        selected = _find_best_combination(rooms, 100)

        self.assertIsNone(selected)

        def test_returns_none_when_total_capacity_is_insufficient(self):
            rooms = [
                self.make_room("R1", 30, Room.CLASSROOM, room_id=1),
                self.make_room("R2", 40, Room.CLASSROOM, room_id=2),
                self.make_room("R3", 20, Room.CLASSROOM, room_id=3),
            ]

            selected = _find_best_combination(rooms, 100)

            self.assertIsNone(selected)


class RoomAllocationDatabaseTests(TestCase):

    def setUp(self):
        self.academic_year = AcademicYear.objects.create(
            name="2026/2027",
            is_active=True,
        )

        self.session = ExamSession.objects.create(
            name=ExamSession.MORNING,
            start_time=time(8, 0),
            end_time=time(10, 0),
        )

    def create_schedule(self, total_students, course_code):
        course = Course.objects.create(
            code=course_code,
            title=f"Course {course_code}",
            year_level=1,
            semester=1,
            program_type=Course.REGULAR,
            is_department_owned=True,
        )

        exam = Exam.objects.create(
            academic_year=self.academic_year,
            course=course,
            semester=1,
            total_students=total_students,
        )

        return ExamSchedule.objects.create(
            exam=exam,
            date=date(2027, 1, 5),
            session=self.session,
        )

    def create_room(self, name, capacity, room_type=Room.CLASSROOM):
        return Room.objects.create(
            name=name,
            building="Block A",
            physical_capacity=capacity,
            exam_capacity=capacity,
            room_type=room_type,
            is_active=True,
        )

    def test_successful_allocation_distributes_students(self):
        schedule = self.create_schedule(80, "CS101")

        self.create_room("Room 1", 50)
        self.create_room("Room 2", 40)

        result = allocate_exam_rooms(schedule)

        allocations = ExamRoomAllocation.objects.filter(
            exam_schedule=schedule
        )

        self.assertEqual(result["allocation_type"], "CLASSROOMS")
        self.assertEqual(result["rooms_used"], 2)
        self.assertEqual(allocations.count(), 2)

        self.assertEqual(
            sum(a.allocated_students for a in allocations),
            80,
        )

        for allocation in allocations:
            self.assertGreater(allocation.allocated_students, 0)
            self.assertLessEqual(
                allocation.allocated_students,
                allocation.room.exam_capacity,
            )
            self.assertTrue(allocation.is_auto)

    def test_occupied_room_is_not_selected(self):
        first_schedule = self.create_schedule(30, "CS101")
        second_schedule = self.create_schedule(40, "CS102")

        occupied_room = self.create_room("Room 1", 50)
        available_room = self.create_room("Room 2", 50)

        ExamRoomAllocation.objects.create(
            exam_schedule=first_schedule,
            room=occupied_room,
            allocated_students=30,
        )

        allocate_exam_rooms(second_schedule)

        allocations = ExamRoomAllocation.objects.filter(
            exam_schedule=second_schedule
        )

        self.assertEqual(allocations.count(), 1)
        self.assertEqual(
            allocations.first().room,
            available_room,
        )

    def test_existing_allocations_are_preserved(self):
        schedule = self.create_schedule(30, "CS101")
        room = self.create_room("Room 1", 50)

        original_allocation = ExamRoomAllocation.objects.create(
            exam_schedule=schedule,
            room=room,
            allocated_students=30,
        )

        with self.assertRaises(RoomAllocationError):
            allocate_exam_rooms(schedule)

        self.assertEqual(
            ExamRoomAllocation.objects.filter(
                exam_schedule=schedule
            ).count(),
            1,
        )

        original_allocation.refresh_from_db()
        self.assertEqual(original_allocation.allocated_students, 30)

    def test_zero_students_raises_error(self):
        schedule = self.create_schedule(0, "CS101")
        self.create_room("Room 1", 50)

        with self.assertRaises(RoomAllocationError):
            allocate_exam_rooms(schedule)

        self.assertFalse(
            ExamRoomAllocation.objects.filter(
                exam_schedule=schedule
            ).exists()
        )

    def test_insufficient_capacity_creates_no_allocations(self):
        schedule = self.create_schedule(100, "CS101")

        self.create_room("Room 1", 40)
        self.create_room("Room 2", 30)

        with self.assertRaises(RoomAllocationError):
            allocate_exam_rooms(schedule)

        self.assertFalse(
            ExamRoomAllocation.objects.filter(
                exam_schedule=schedule
            ).exists()
        )
