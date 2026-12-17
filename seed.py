from db import connect
from werkzeug.security import generate_password_hash
from contextlib import closing

with closing(connect(False)) as db:
    c = db.cursor()
    try:
        if c.execute('SELECT COUNT(*) FROM Users').fetchone()[0]:
            raise SystemExit('Users already exist. Seed skipped to protect existing records.')
        ids = {}
        for user, name, role in [('admin','Exam Administrator','Admin'),('faculty','Ali Ahmed','Faculty'),('student','Sara Khan','Student'),('student2','Ahmed Raza','Student')]:
            ids[user] = c.execute('INSERT INTO Users(Username,PasswordHash,FullName,Role) OUTPUT INSERTED.UserID VALUES(?,?,?,?)', user,generate_password_hash('Demo@123'),name,role).fetchone()[0]
        c.execute('INSERT INTO Students VALUES(?,?,?)',ids['student'],'BSCS-001','BS Computer Science')
        c.execute('INSERT INTO Students VALUES(?,?,?)',ids['student2'],'BSCS-002','BS Computer Science')
        c.execute('INSERT INTO Courses VALUES(?,?,?)','CS301','Database Management Systems',3)
        c.execute('INSERT INTO Courses VALUES(?,?,?)','CS302','Human Computer Interaction',3)
        sem = c.execute('INSERT INTO Semesters(SemesterName) OUTPUT INSERTED.SemesterID VALUES(?)','Fall 2026').fetchone()[0]
        for course in ['CS301','CS302']:
            offer = c.execute('INSERT INTO Offerings(CourseID,SemesterID,FacultyID) OUTPUT INSERTED.OfferingID VALUES(?,?,?)',course,sem,ids['faculty']).fetchone()[0]
            for username in ['student','student2']:
                c.execute('INSERT INTO Enrollments(StudentID,OfferingID) VALUES(?,?)',ids[username],offer)
        db.commit()
        print('Demo data created. Password for all demo users: Demo@123')
    except BaseException:
        db.rollback()
        raise
