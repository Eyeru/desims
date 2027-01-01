
from django.test import SimpleTestCase

from rooms.models import Room
from allocations.services import (
    _find_best_combination,
    _select_rooms,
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
