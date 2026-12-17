# UniExam — University Examination & Result Management System

A local academic web application built using HTML, CSS, Python Flask and Microsoft SQL Server (not SQLite). It includes three roles: Admin, Faculty and Student.

## 1. Windows setup (VS Code + SSMS)

Install Python 3.10 or newer, SQL Server Express or Developer Edition, SQL Server Management Studio (SSMS), and Microsoft ODBC Driver 18 for SQL Server. VS Code is optional but recommended. SSMS is a management tool, not the database engine.

1. Open SSMS and connect to your SQL Server instance using Windows Authentication. Common instance name: `.\SQLEXPRESS`. Use the actual server name displayed in SSMS if different.
2. Open `database.sql` in SSMS and execute the whole script (F5). It creates `UniversityExamDB`, tables, indexes and stored procedures. Run this schema script only once in a new database. It is intentionally not destructive or rerunnable.
3. Extract this ZIP, open its project folder in VS Code and open a PowerShell terminal in that folder.
4. Run:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

5. Open `.env` and set `DB_SERVER` to the same instance used in SSMS. Keep `DB_NAME=UniversityExamDB`. The default uses Windows Authentication; the Windows user running Python needs database access. If using SQL authentication, configure `DB_USER` and `DB_PASSWORD` instead. The local demo trusts the SQL Server certificate (`DB_TRUST_CERT=yes`); use a trusted certificate and `no` for deployments.
6. Populate sample records and run the web server:

```powershell
.\.venv\Scripts\python.exe seed.py
.\.venv\Scripts\python.exe app.py
```

7. Open http://127.0.0.1:5000 in your browser. Leave the terminal running. Press Ctrl+C to stop. Run only `app.py` on subsequent starts; `seed.py` is for an empty database and refuses to overwrite existing users.

## 2. Demo accounts

| Username | Password | Role |
|---|---|---|
| admin | Demo@123 | Admin |
| faculty | Demo@123 | Faculty |
| student | Demo@123 | Student (BSCS-001) |
| student2 | Demo@123 | Student (BSCS-002) |

These credentials are for a local classroom demo only. Use new passwords, a persistent random SECRET_KEY, HTTPS and a least-privilege SQL service account before deployment. The application implements role authorization at the Flask route and query/procedure level; it does not create individual SQL Server logins for each end user.

## 3. Recommended presentation flow

1. Log in as admin: register a student or faculty member, create a course and semester, assign a faculty member, enroll a student. Sample courses and enrollments are already available.
2. Log in as faculty: open CS301, enter marks for both students. For example, 25/30 + 44/50 + 18/20 = 87/100, Grade A. Enter attendance 18 of 20 (90%). Save each record separately.
3. Try publishing before entering all marks: the procedure rejects publication. After all marks are saved, publish results. Editing is then closed for that offering.
4. Log in as student: view the published result card. The second course stays marked as awaiting publication until separately published. Students cannot access faculty or admin URLs and can only see their own enrolled courses/results.
5. Run `demo_queries.sql` in SSMS to show indexes, stored procedure definitions, results and audit history.

## 4. DBMS concepts and viva explanation

| Concept | Implementation |
|---|---|
| Atomicity | SaveMarks updates marks and inserts an audit record in one transaction. PublishResults inserts all result records and sets publication status in one transaction. Errors roll back the transaction. |
| Consistency | PKs, FKs, UNIQUE and CHECK constraints enforce valid references, unique roll numbers, valid marks and attendance. Publication requires complete marks. |
| Isolation | UPDLOCK and HOLDLOCK on the offering serialize saves, enrollment and publication for that offering. A ROWVERSION comparison rejects stale updates. |
| Durability | SQL Server persists committed transactions using its transaction log under normal durable database configuration. |
| Indexing | Unique index on Students.RollNumber, primary key index on Courses.CourseID, nonclustered index IX_Offerings_Semester on (SemesterID, CourseID), additional offering/faculty indexes. |
| Authentication | Account passwords are stored as salted hashes (Werkzeug), verified during login. |
| Authorization | Admin manages registrations and enrollment; faculty manages only assigned offerings; student has read-only access to own published results. |
| Normalization | Separate tables for users, student profiles, courses, semesters, offerings, enrollments, results and audit. Results are deliberately stored as a publication snapshot. |

### Concurrency demonstration (two tabs)
Open the same unpublished offering in two browser tabs under the faculty account. Save a student's record in tab A. Without refreshing tab B, submit a different mark for that same record. The old ROWVERSION causes the database to reject the stale update; no audit row is written for the rejected operation. Reload and try again. SQL Server may take key/page locks rather than literal row locks; the offering lock intentionally serializes edits for the same offering for simplicity.

### ACID demonstration
Try to publish an offering with a missing mark record. Check the Results table before and after: no partial published result should appear. Once complete, publish and verify all corresponding records and Published=1. For a rollback demo in SSMS see `demo_queries.sql`.

## 5. ERD (relationships)

```mermaid
erDiagram
    USERS ||--o| STUDENTS : profile
    USERS ||--o{ OFFERINGS : teaches
    COURSES ||--o{ OFFERINGS : offered_as
    SEMESTERS ||--o{ OFFERINGS : contains
    STUDENTS ||--o{ ENROLLMENTS : registers
    OFFERINGS ||--o{ ENROLLMENTS : contains
    ENROLLMENTS ||--o| RESULTS : generates
    ENROLLMENTS ||--o{ MARKSAUDIT : records
    USERS ||--o{ MARKSAUDIT : changes
```

## 6. Assumptions and limitations

- One offering per course and semester; a single assigned faculty member per offering.
- Marks: midterm 30, final 50, internal 20. Grades A >=85, B >=75, C >=65, D >=50, F otherwise. These are sample rules, not an official university grading policy.
- Attendance is stored as aggregate attended/total classes rather than a daily attendance register. No GPA, exam timetable, transcript export, password reset, or post-publication correction workflow is included.
- This is a local academic prototype. The source and templates have been checked, but SQL Server integration must be tested on your installed instance.

## 7. Troubleshooting

- `Data source name not found`: install ODBC Driver 18 or set DB_DRIVER to the installed SQL Server ODBC driver.
- `Server not found`: check the exact instance name, SQL Server service and connectivity in SSMS.
- `Login failed`: check Windows or SQL authentication and database permissions.
- `Invalid object name Users`: execute database.sql in SSMS and verify the database in .env.
- `py is not recognized`: install Python with its launcher or substitute `python` for `py`.
- `Address already in use`: stop the other Flask instance or change the port in app.py.

Reference: https://learn.microsoft.com/en-us/sql/relational-databases/sql-server-transaction-locking-and-row-versioning-guide
