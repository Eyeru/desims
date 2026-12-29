# DESIMS – Department Examination Management System

**DESIMS** is a web-based examination management system designed to simplify and improve examination planning and administration at university departments.

The system helps department administrators manage the examination workflow, including semester planning, examination scheduling, room allocation, invigilator assignment, conflict detection, and report generation.

It aims to reduce the manual effort, scheduling errors, and coordination challenges associated with traditional Word- and Excel-based examination management.

## Project Objectives

- Automate departmental examination planning and scheduling.
- Simplify examination administration and timetable management.
- Allocate examination rooms based on capacity and availability.
- Manage invigilator eligibility, availability, and workload.
- Identify examination, room, and staff-related conflicts.
- Generate useful examination management reports.
- Reduce repetitive manual work and administrative errors.

## Technology Stack

### Backend
- Python
- Django 5
- Django REST Framework
- SQLite (development database)

### Frontend
- React
- TypeScript
- Vite
- Axios
- React Router

### Reporting
- OpenPyXL (Excel reports)
- ReportLab (PDF reports)

## Core Modules

| Module | Description |
|---|---|
| Academics | Academic years, examination sessions, periods, and holidays |
| Semester Setup | Semester planning and examination plan configuration |
| Courses | Course management |
| Staff | Academic staff and instructor management |
| Rooms | Examination room management |
| Exams | Examination records and student counts |
| Scheduling | Examination timetable generation and management |
| Allocations | Examination room allocation |
| Invigilation | Invigilator eligibility and assignment management |
| Dashboard | Examination overview and statistics |
| Conflicts | Examination resource and capacity conflict detection |
| Reports | Examination reporting and exports |

## Key Features

### Examination Planning and Scheduling
- Semester-based examination planning.
- Automated examination timetable generation.
- Morning, afternoon, and mixed session preferences.
- Examination date and session management.
- Finalization status management for examination schedules.

### Examination Room Allocation
- Automatic room selection based on examination capacity.
- Classroom-first allocation, followed by halls and mixed allocation when necessary.
- Room availability checks to prevent double booking.

### Invigilation Management
- Automatic invigilator assignment.
- Eligibility filtering based on staff type and examination program.
- Exclusion of inactive staff and technical assistants.
- Prevention of simultaneous assignments.
- Maximum of two invigilation assignments per staff member per day.
- Workload balancing through least-assigned-first selection.

### Conflict Detection and Reporting
- Room conflict detection.
- Staff workload checks.
- Examination room capacity checks.
- Examination reports and Excel/PDF export capabilities.
- Dashboard statistics.

## Important Examination Rules

DESIMS incorporates departmental examination rules, including:

- Regular examinations are scheduled on weekdays, excluding holidays.
- Extension examinations may be scheduled on weekends but not holidays.
- Examinations within the same semester plan have at least one full calendar day between them.
- Different semester plans can use the same date and session, subject to resource availability.
- Classrooms are prioritized over halls during room allocation.
- Classrooms require one invigilator, while examination halls require two.
- A staff member cannot supervise simultaneous examinations or receive more than two assignments per day.

## Project Structure

```text
desip/
├── academics/
├── semester_setup/
├── courses/
├── staff/
├── rooms/
├── exams/
├── scheduling/
├── allocations/
├── invigilation/
├── dashboard/
├── conflicts/
├── reports/
├── teaching_schedule/
├── core_engine/
├── api/
├── desims/
├── desims-ui/
│   └── src/
├── requirements.txt
├── manage.py
└── README.md
```

The backend is organized into Django applications, while the frontend is maintained separately using React and TypeScript.

## Running the Project Locally

### Prerequisites

- Python
- Node.js and npm
- Git

### 1. Clone the repository

```bash
git clone https://github.com/Eyeru/desims.git
cd desims
```

### 2. Set up the backend

Create and activate a virtual environment:

**Windows PowerShell**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Install dependencies:

```powershell
pip install -r requirements.txt
```

Apply database migrations:

```powershell
python manage.py migrate
```

Start the Django development server:

```powershell
python manage.py runserver
```

Backend address:

`http://127.0.0.1:8000/`

### 3. Set up the frontend

Open another terminal and navigate to the frontend directory:

```powershell
cd desims-ui
npm install
npm run dev
```

Open the local frontend URL displayed by Vite in your terminal.

## Development Status

DESIMS is actively under development.

The project currently includes the main examination management modules, backend business logic, REST API integration, and React frontend.

Current development priorities include:

- Expanding automated backend tests.
- Improving frontend workflows and validation.
- Completing end-to-end testing.
- Strengthening conflict detection and finalization safeguards.
- Improving documentation and deployment readiness.

## Future Improvements

- Comprehensive automated testing.
- Authentication and role-based access control.
- Enhanced examination workflow and validation.
- Improved reporting and export functionality.
- Production deployment and configuration.

## Author

**Eyerusalem Yeshewaber**

Computer Science Department  
University of Gondar, Ethiopia

---

**DESIMS – Making Examination Management More Efficient.**