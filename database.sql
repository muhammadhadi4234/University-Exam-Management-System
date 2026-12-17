-- Run once in SQL Server Management Studio (SSMS).
IF DB_ID(N'UniversityExamDB') IS NULL EXEC(N'CREATE DATABASE UniversityExamDB');
GO
USE UniversityExamDB;
GO
CREATE TABLE Users (
 UserID INT IDENTITY PRIMARY KEY, Username NVARCHAR(80) NOT NULL UNIQUE,
 PasswordHash NVARCHAR(512) NOT NULL, FullName NVARCHAR(120) NOT NULL,
 Role NVARCHAR(12) NOT NULL CHECK (Role IN ('Admin','Faculty','Student'))
);
CREATE TABLE Students (
 StudentID INT PRIMARY KEY REFERENCES Users(UserID),
 RollNumber NVARCHAR(30) NOT NULL, Program NVARCHAR(80) NOT NULL,
 CONSTRAINT UQ_Students_RollNumber UNIQUE (RollNumber)
);
CREATE TABLE Courses (
 CourseID NVARCHAR(20) PRIMARY KEY, CourseName NVARCHAR(120) NOT NULL,
 CreditHours INT NOT NULL CHECK (CreditHours BETWEEN 1 AND 6)
);
CREATE TABLE Semesters (
 SemesterID INT IDENTITY PRIMARY KEY, SemesterName NVARCHAR(50) NOT NULL UNIQUE
);
CREATE TABLE Offerings (
 OfferingID INT IDENTITY PRIMARY KEY,
 CourseID NVARCHAR(20) NOT NULL REFERENCES Courses(CourseID),
 SemesterID INT NOT NULL REFERENCES Semesters(SemesterID),
 FacultyID INT NOT NULL REFERENCES Users(UserID),
 Published BIT NOT NULL DEFAULT 0,
 CONSTRAINT UQ_Offering UNIQUE (CourseID, SemesterID)
);
CREATE TABLE Enrollments (
 EnrollmentID INT IDENTITY PRIMARY KEY,
 StudentID INT NOT NULL REFERENCES Students(StudentID),
 OfferingID INT NOT NULL REFERENCES Offerings(OfferingID),
 Midterm INT NULL CHECK (Midterm BETWEEN 0 AND 30),
 FinalExam INT NULL CHECK (FinalExam BETWEEN 0 AND 50),
 InternalMarks INT NULL CHECK (InternalMarks BETWEEN 0 AND 20),
 Attended INT NOT NULL DEFAULT 0,
 TotalClasses INT NOT NULL DEFAULT 0,
 VersionStamp ROWVERSION NOT NULL,
 CONSTRAINT CK_Attendance CHECK (Attended >= 0 AND TotalClasses >= Attended),
 CONSTRAINT UQ_Enrollment UNIQUE (StudentID, OfferingID)
);
CREATE TABLE Results (
 EnrollmentID INT PRIMARY KEY REFERENCES Enrollments(EnrollmentID),
 TotalMarks INT NOT NULL CHECK (TotalMarks BETWEEN 0 AND 100),
 Grade VARCHAR(2) NOT NULL CHECK (Grade IN ('A','B','C','D','F')),
 PublishedAt DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME()
);
CREATE TABLE MarksAudit (
 AuditID INT IDENTITY PRIMARY KEY, EnrollmentID INT NOT NULL REFERENCES Enrollments(EnrollmentID),
 FacultyID INT NOT NULL REFERENCES Users(UserID), OldTotal INT NULL, NewTotal INT NULL,
 ChangedAt DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME()
);
-- RollNumber and CourseID already have unique/primary key indexes.
CREATE INDEX IX_Offerings_Semester ON Offerings(SemesterID, CourseID);
CREATE INDEX IX_Offerings_Faculty ON Offerings(FacultyID);
CREATE INDEX IX_Enrollments_Offering ON Enrollments(OfferingID);
GO
CREATE PROCEDURE dbo.EnrollStudent @StudentID INT, @OfferingID INT AS
BEGIN
 SET NOCOUNT ON; SET XACT_ABORT ON;
 BEGIN TRY
  BEGIN TRAN;
  IF NOT EXISTS (SELECT 1 FROM Offerings WITH (UPDLOCK,HOLDLOCK) WHERE OfferingID=@OfferingID AND Published=0)
   THROW 50001, 'Offering does not exist or is already published.', 1;
  INSERT INTO Enrollments(StudentID,OfferingID) VALUES(@StudentID,@OfferingID);
  COMMIT;
 END TRY
 BEGIN CATCH
  IF XACT_STATE() <> 0 ROLLBACK;
  THROW;
 END CATCH
END;
GO
CREATE PROCEDURE dbo.SaveMarks
 @FacultyID INT, @OfferingID INT, @EnrollmentID INT, @Version BINARY(8),
 @Midterm INT, @FinalExam INT, @InternalMarks INT, @Attended INT, @TotalClasses INT
AS
BEGIN
 SET NOCOUNT ON; SET XACT_ABORT ON;
 BEGIN TRY
  BEGIN TRAN;
  -- Lock offering first, consistently in save, enroll and publish.
  IF NOT EXISTS (SELECT 1 FROM Offerings WITH (UPDLOCK,HOLDLOCK)
    WHERE OfferingID=@OfferingID AND FacultyID=@FacultyID AND Published=0)
   THROW 50002, 'Access denied or results already published.', 1;
  IF @Midterm IS NULL OR @FinalExam IS NULL OR @InternalMarks IS NULL
   THROW 50007, 'All marks are required.', 1;
  DECLARE @OldTotal INT;
  SELECT @OldTotal=Midterm+FinalExam+InternalMarks FROM Enrollments WITH (UPDLOCK,HOLDLOCK)
   WHERE EnrollmentID=@EnrollmentID AND OfferingID=@OfferingID;
  UPDATE Enrollments SET Midterm=@Midterm, FinalExam=@FinalExam, InternalMarks=@InternalMarks,
   Attended=@Attended,TotalClasses=@TotalClasses
   WHERE EnrollmentID=@EnrollmentID AND OfferingID=@OfferingID AND VersionStamp=@Version;
  IF @@ROWCOUNT <> 1 THROW 50003, 'Record changed by another session. Reload and try again.', 1;
  INSERT INTO MarksAudit(EnrollmentID,FacultyID,OldTotal,NewTotal)
   VALUES(@EnrollmentID,@FacultyID,@OldTotal,@Midterm+@FinalExam+@InternalMarks);
  COMMIT;
 END TRY
 BEGIN CATCH
  IF XACT_STATE() <> 0 ROLLBACK;
  THROW;
 END CATCH
END;
GO
CREATE PROCEDURE dbo.PublishResults @FacultyID INT, @OfferingID INT AS
BEGIN
 SET NOCOUNT ON; SET XACT_ABORT ON;
 BEGIN TRY
  BEGIN TRAN;
  IF NOT EXISTS (SELECT 1 FROM Offerings WITH (UPDLOCK,HOLDLOCK)
    WHERE OfferingID=@OfferingID AND FacultyID=@FacultyID AND Published=0)
   THROW 50004, 'Access denied or results already published.', 1;
  IF NOT EXISTS (SELECT 1 FROM Enrollments WHERE OfferingID=@OfferingID)
   THROW 50005, 'No students enrolled.', 1;
  IF EXISTS (SELECT 1 FROM Enrollments WHERE OfferingID=@OfferingID AND
   (Midterm IS NULL OR FinalExam IS NULL OR InternalMarks IS NULL))
   THROW 50006, 'Submit all student marks before publishing.', 1;
  INSERT INTO Results(EnrollmentID,TotalMarks,Grade)
  SELECT EnrollmentID, Midterm+FinalExam+InternalMarks,
   CASE WHEN Midterm+FinalExam+InternalMarks >= 85 THEN 'A'
        WHEN Midterm+FinalExam+InternalMarks >= 75 THEN 'B'
        WHEN Midterm+FinalExam+InternalMarks >= 65 THEN 'C'
        WHEN Midterm+FinalExam+InternalMarks >= 50 THEN 'D' ELSE 'F' END
  FROM Enrollments WHERE OfferingID=@OfferingID;
  UPDATE Offerings SET Published=1 WHERE OfferingID=@OfferingID;
  COMMIT;
 END TRY
 BEGIN CATCH
  IF XACT_STATE() <> 0 ROLLBACK;
  THROW;
 END CATCH
END;
GO
