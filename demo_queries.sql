USE UniversityExamDB;
GO
-- Show indexes on roll number, course ID and semester.
EXEC sp_helpindex 'dbo.Students';
EXEC sp_helpindex 'dbo.Courses';
EXEC sp_helpindex 'dbo.Offerings';
GO
-- Result cards and attendance.
SELECT s.RollNumber,u.FullName,o.CourseID,sem.SemesterName,
       e.Midterm,e.FinalExam,e.InternalMarks,r.TotalMarks,r.Grade,
       CAST(100.0*e.Attended/NULLIF(e.TotalClasses,0) AS DECIMAL(5,2)) AS AttendancePercent
FROM Results r JOIN Enrollments e ON e.EnrollmentID=r.EnrollmentID
JOIN Students s ON s.StudentID=e.StudentID JOIN Users u ON u.UserID=s.StudentID
JOIN Offerings o ON o.OfferingID=e.OfferingID JOIN Semesters sem ON sem.SemesterID=o.SemesterID
WHERE o.Published=1;
SELECT * FROM MarksAudit ORDER BY AuditID DESC;
GO
-- View actual transactional stored procedures.
EXEC sp_helptext 'dbo.SaveMarks';
EXEC sp_helptext 'dbo.PublishResults';
GO
-- Simple rollback demonstration: no record should remain.
BEGIN TRANSACTION;
INSERT INTO Courses(CourseID,CourseName,CreditHours)
VALUES ('DEMO-ROLLBACK','Temporary transaction demo',3);
SELECT * FROM Courses WHERE CourseID='DEMO-ROLLBACK';
ROLLBACK TRANSACTION;
SELECT * FROM Courses WHERE CourseID='DEMO-ROLLBACK';
GO
