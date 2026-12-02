
export interface AnnualReport {
    academic_year: {
        id: number;
        name: string;
    };

    exam_scheduling: {
        total_exams: number;
        total_schedules: number;
        exams_without_schedules: number;
        finalized_schedules: number;
        pending_schedules: number;
        morning_schedules: number;
        afternoon_schedules: number;
    };

    room_allocation: {
        total_allocations: number;
        exams_with_rooms: number;
        exams_without_rooms: number;
        rooms_used: number;
        students_allocated: number;
    };

    invigilation: {
        total_assignments: number;
        staff_involved: number;
        exams_without_invigilators: number;
    };

    semester_plans: {
        total_plans: number;
        generated_plans: number;
        plans_with_schedules: number;
        plans_without_schedules: number;
    };
}
