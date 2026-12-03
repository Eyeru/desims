import { useEffect, useState } from "react";
import API from "../services/api";
import type { AcademicYear } from "../types/AcademicYear";
import type { AnnualReport } from "../types/AnnualReport";
import Header from "../components/Header";
import {
    BarChart,
    Bar,
    XAxis,
    YAxis,
    CartesianGrid,
    Tooltip,
    ResponsiveContainer,
} from "recharts";


function Reports() {
    const [years, setYears] = useState<AcademicYear[]>([]);
    const [selectedYearId, setSelectedYearId] = useState("");
    const [report, setReport] = useState<AnnualReport | null>(null);
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");
    const schedulingChartData = report
        ? [
            {
                name: "Generated",
                value: report.exam_scheduling.total_schedules,
            },
            {
                name: "Pending",
                value: report.exam_scheduling.pending_schedules,
            },
            {
                name: "Unscheduled",
                value: report.exam_scheduling.exams_without_schedules,
            },
        ]
        : [];

    useEffect(() => {
        API.get<AcademicYear[]>("academic-years/")
            .then((response) => {
                setYears(response.data);

                const activeYear = response.data.find(
                    (year) => year.is_active
                );

                if (activeYear) {
                    setSelectedYearId(String(activeYear.id));
                }
            })
            .catch(() => {
                setError("Failed to load academic years.");
            });
    }, []);

    useEffect(() => {
        if (!selectedYearId) {
            setReport(null);
            return;
        }

        setLoading(true);
        setError("");

        API.get<AnnualReport>(
            `reports/annual/?academic_year_id=${selectedYearId}`
        )
            .then((response) => {
                setReport(response.data);
            })
            .catch(() => {
                setReport(null);
                setError("Failed to load annual report.");
            })
            .finally(() => {
                setLoading(false);
            });
    }, [selectedYearId]);
        return (
        <>
            <Header />

            <main className="dashboard">
                <section className="active-plan-card">
                    <h2>Annual Examination Report</h2>

                    <p className="active-plan-description">
                        Examination scheduling and management summary
                        for the selected academic year.
                    </p>

                    <label htmlFor="report-academic-year">
                        Select Academic Year
                    </label>

                    <select
                        id="report-academic-year"
                        value={selectedYearId}
                        onChange={(event) =>
                            setSelectedYearId(event.target.value)
                        }
                    >
                        <option value="">Select academic year</option>

                        {years.map((year) => (
                            <option key={year.id} value={year.id}>
                                {year.name}
                            </option>
                        ))}
                    </select>

                    {error && <p role="alert">{error}</p>}

                    {loading && <p>Loading annual report...</p>}

                    {report && !loading && (
                        <>
                            <h3>
                                Academic Year: {report.academic_year.name}
                            </h3>
                            <div className="report-chart-section">
                                <h3>Exam Scheduling Status</h3>

                                <ResponsiveContainer width="100%" height={300}>
                                    <BarChart data={schedulingChartData}>
                                        <CartesianGrid strokeDasharray="3 3" />
                                        <XAxis dataKey="name" />
                                        <YAxis allowDecimals={false} />
                                        <Tooltip />
                                        <Bar
                                            dataKey="value"
                                            fill="#174c35"
                                            radius={[6, 6, 0, 0]}
                                        />
                                    </BarChart>
                                </ResponsiveContainer>
                            </div>

                            <div className="report-summary-grid">
                                <div className="report-summary-card">
                                    <h4>Total Exams</h4>
                                    <p>{report.exam_scheduling.total_exams}</p>
                                </div>

                                <div className="report-summary-card">
                                    <h4>Schedules Generated</h4>
                                    <p>{report.exam_scheduling.total_schedules}</p>
                                </div>

                                <div className="report-summary-card">
                                    <h4>Finalized Schedules</h4>
                                    <p>{report.exam_scheduling.finalized_schedules}</p>
                                </div>

                                <div className="report-summary-card">
                                    <h4>Rooms Used</h4>
                                    <p>{report.room_allocation.rooms_used}</p>
                                </div>

                                <div className="report-summary-card">
                                    <h4>Students Allocated</h4>
                                    <p>{report.room_allocation.students_allocated}</p>
                                </div>

                                <div className="report-summary-card">
                                    <h4>Staff Involved</h4>
                                    <p>{report.invigilation.staff_involved}</p>
                                </div>
                            </div>
                            <div className="report-detail-section">
                                <h3>Exam Scheduling</h3>

                                <table>
                                    <tbody>
                                        <tr>
                                            <td>Total Exams Generated</td>
                                            <td>{report.exam_scheduling.total_exams}</td>
                                        </tr>
                                        <tr>
                                            <td>Total Schedules Generated</td>
                                            <td>{report.exam_scheduling.total_schedules}</td>
                                        </tr>
                                        <tr>
                                            <td>Exams Without Schedules</td>
                                            <td>{report.exam_scheduling.exams_without_schedules}</td>
                                        </tr>
                                        <tr>
                                            <td>Finalized Schedules</td>
                                            <td>{report.exam_scheduling.finalized_schedules}</td>
                                        </tr>
                                        <tr>
                                            <td>Pending Schedules</td>
                                            <td>{report.exam_scheduling.pending_schedules}</td>
                                        </tr>
                                        <tr>
                                            <td>Morning Schedules</td>
                                            <td>{report.exam_scheduling.morning_schedules}</td>
                                        </tr>
                                        <tr>
                                            <td>Afternoon Schedules</td>
                                            <td>{report.exam_scheduling.afternoon_schedules}</td>
                                        </tr>
                                    </tbody>
                                </table>
                            </div>

                            
                            <div className="report-detail-section">

                                <h3>Room Allocation</h3>

                                <table>
                                    <tbody>
                                        <tr>
                                            <td>Total Room Allocations</td>
                                            <td>{report.room_allocation.total_allocations}</td>
                                        </tr>
                                        <tr>
                                            <td>Exams With Rooms</td>
                                            <td>{report.room_allocation.exams_with_rooms}</td>
                                        </tr>
                                        <tr>
                                            <td>Exams Without Rooms</td>
                                            <td>{report.room_allocation.exams_without_rooms}</td>
                                        </tr>
                                        <tr>
                                            <td>Rooms Used</td>
                                            <td>{report.room_allocation.rooms_used}</td>
                                        </tr>
                                        <tr>
                                            <td>Students Allocated</td>
                                            <td>{report.room_allocation.students_allocated}</td>
                                        </tr>
                                    </tbody>
                                </table>
                            </div>
                            <div className="report-detail-section">

                                <h3>Invigilation</h3>

                                <table>
                                    <tbody>
                                        <tr>
                                            <td>Total Assignments</td>
                                            <td>{report.invigilation.total_assignments}</td>
                                        </tr>
                                        <tr>
                                            <td>Staff Involved</td>
                                            <td>{report.invigilation.staff_involved}</td>
                                        </tr>
                                        <tr>
                                            <td>Exams Without Invigilators</td>
                                            <td>{report.invigilation.exams_without_invigilators}</td>
                                        </tr>
                                    </tbody>
                                </table>
                            </div>
                            <div className="report-detail-section">

                                <h3>Semester Plans</h3>

                                <table>
                                    <tbody>
                                        <tr>
                                            <td>Total Semester Plans</td>
                                            <td>{report.semester_plans.total_plans}</td>
                                        </tr>
                                        <tr>
                                            <td>Generated Plans</td>
                                            <td>{report.semester_plans.generated_plans}</td>
                                        </tr>
                                        <tr>
                                            <td>Plans With Schedules</td>
                                            <td>{report.semester_plans.plans_with_schedules}</td>
                                        </tr>
                                        <tr>
                                            <td>Plans Without Schedules</td>
                                            <td>{report.semester_plans.plans_without_schedules}</td>
                                        </tr>
                                    </tbody>
                                </table>
                            </div>
                        </>
                    )}
                </section>
            </main>
        </>
    );
    }

export default Reports;