import os
import secrets
import hmac
from contextlib import closing
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, abort
from werkzeug.security import generate_password_hash, check_password_hash
import pyodbc
from db import connect

app = Flask(__name__)
app.secret_key = os.getenv('SECRET_KEY') or secrets.token_hex(32)
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax')

@app.context_processor
def inject():
    if 'csrf' not in session:
        session['csrf'] = secrets.token_hex(32)
    return {'csrf': session['csrf']}

@app.before_request
def check_csrf():
    if request.method == 'POST' and (not session.get('csrf') or not hmac.compare_digest(session['csrf'],request.form.get('csrf',''))):
        abort(400)

def role_required(role):
    def decorate(fn):
        @wraps(fn)
        def wrapped(*args, **kwargs):
            if not session.get('uid'):
                return redirect(url_for('login'))
            if session.get('role') != role:
                abort(403)
            return fn(*args, **kwargs)
        return wrapped
    return decorate

def rows(c, sql, *args):
    c.execute(sql,*args)
    keys = [x[0] for x in c.description]
    return [dict(zip(keys,r)) for r in c.fetchall()]

def val(key, limit=120):
    v = request.form.get(key,'').strip()
    if not v or len(v)>limit:
        raise ValueError(f'{key} is required (maximum {limit} characters).')
    return v

def number(key, lo=0, hi=2147483647):
    try:
        n=int(request.form.get(key,''))
    except ValueError:
        raise ValueError(f'{key} must be a whole number.')
    if not lo <= n <= hi:
        raise ValueError(f'{key} must be between {lo} and {hi}.')
    return n

def db_error(exc):
    raw = str(exc)
    messages = {50001:'Offering is unavailable or already published.',50002:'You cannot edit this offering.',50003:'Someone updated this record first. Reload and enter your changes again.',50004:'You cannot publish this offering.',50005:'Enroll students before publishing.',50006:'Enter marks for every enrolled student before publishing.'}
    for code, message in messages.items():
        if f'({code})' in raw:
            return message
    if '(2627)' in raw or '(2601)' in raw:
        return 'This record already exists. Use a unique value.'
    if '(547)' in raw:
        return 'Invalid related record or value. Check your entries.'
    app.logger.warning('Database operation failed: %s',exc)
    return 'Database operation failed. Check the SQL Server connection and input.'

@app.route('/')
def home():
    return redirect(url_for({'Admin':'admin','Faculty':'faculty','Student':'student'}.get(session.get('role'),'login')))

@app.route('/login',methods=['GET','POST'])
def login():
    if request.method=='POST':
        try:
            with closing(connect()) as db:
                user=db.cursor().execute('SELECT UserID,Username,PasswordHash,FullName,Role FROM Users WHERE Username=?',request.form.get('username','').strip()).fetchone()
            if user and check_password_hash(user.PasswordHash,request.form.get('password','')):
                session.clear()
                session.update(uid=user.UserID, role=user.Role, name=user.FullName)
                return redirect(url_for('home'))
            flash('Incorrect username or password.','error')
        except pyodbc.Error as exc:
            flash(db_error(exc),'error')
    return render_template('login.html')

@app.post('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

@app.route('/admin', methods=['GET','POST'])
@role_required('Admin')
def admin():
    if request.method=='POST':
        try:
            action=request.form.get('action')
            with closing(connect(False)) as db:
                c=db.cursor()
                try:
                    if action in ('student','faculty'):
                        password=val('password',128)
                        if len(password)<8: raise ValueError('Password must have at least 8 characters.')
                        uid=c.execute('INSERT INTO Users(Username,PasswordHash,FullName,Role) OUTPUT INSERTED.UserID VALUES(?,?,?,?)',val('username',80),generate_password_hash(password),val('full_name'),action.title()).fetchone()[0]
                        if action=='student':
                            c.execute('INSERT INTO Students VALUES(?,?,?)',uid,val('roll_number',30),val('program',80))
                    elif action=='course':
                        c.execute('INSERT INTO Courses VALUES(?,?,?)',val('course_id',20),val('course_name'),number('credit_hours',1,6))
                    elif action=='semester':
                        c.execute('INSERT INTO Semesters(SemesterName) VALUES(?)',val('semester_name',50))
                    elif action=='offering':
                        faculty_id=number('faculty_id',1)
                        if not c.execute("SELECT 1 FROM Users WHERE UserID=? AND Role='Faculty'",faculty_id).fetchone(): raise ValueError('Select a valid faculty account.')
                        c.execute('INSERT INTO Offerings(CourseID,SemesterID,FacultyID) VALUES(?,?,?)',val('course_id',20),number('semester_id',1),faculty_id)
                    elif action=='enroll':
                        c.execute('EXEC dbo.EnrollStudent ?,?',number('student_id',1),number('offering_id',1))
                    else: raise ValueError('Unknown action.')
                    db.commit()
                except BaseException:
                    db.rollback()
                    raise
            flash('Record saved successfully.','success')
        except ValueError as exc: flash(str(exc),'error')
        except pyodbc.Error as exc: flash(db_error(exc),'error')
        return redirect(url_for('admin'))
    try:
        with closing(connect()) as db:
            c=db.cursor()
            students=rows(c,'SELECT s.StudentID,s.RollNumber,u.FullName,u.Username,s.Program FROM Students s JOIN Users u ON u.UserID=s.StudentID ORDER BY s.RollNumber')
            faculty_list=rows(c,"SELECT UserID,FullName,Username FROM Users WHERE Role='Faculty' ORDER BY FullName")
            courses=rows(c,'SELECT * FROM Courses ORDER BY CourseID')
            semesters=rows(c,'SELECT * FROM Semesters ORDER BY SemesterID DESC')
            offerings=rows(c,'SELECT o.OfferingID,o.CourseID,o.Published,c.CourseName,s.SemesterName,u.FullName,(SELECT COUNT(*) FROM Enrollments e WHERE e.OfferingID=o.OfferingID) AS StudentCount FROM Offerings o JOIN Courses c ON c.CourseID=o.CourseID JOIN Semesters s ON s.SemesterID=o.SemesterID JOIN Users u ON u.UserID=o.FacultyID ORDER BY o.OfferingID DESC')
        return render_template('admin.html',students=students,faculty=faculty_list,courses=courses,semesters=semesters,offerings=offerings)
    except pyodbc.Error as exc:
        flash(db_error(exc),'error'); return render_template('error.html'),503

@app.get('/faculty')
@role_required('Faculty')
def faculty():
    try:
        with closing(connect()) as db:
            data=rows(db.cursor(),'SELECT o.OfferingID,o.CourseID,o.Published,c.CourseName,s.SemesterName,(SELECT COUNT(*) FROM Enrollments e WHERE e.OfferingID=o.OfferingID) AS StudentCount FROM Offerings o JOIN Courses c ON c.CourseID=o.CourseID JOIN Semesters s ON s.SemesterID=o.SemesterID WHERE o.FacultyID=? ORDER BY o.OfferingID',session['uid'])
        return render_template('faculty.html',offerings=data)
    except pyodbc.Error as exc:
        flash(db_error(exc),'error'); return render_template('error.html'),503

@app.route('/faculty/offering/<int:oid>',methods=['GET','POST'])
@role_required('Faculty')
def offering(oid):
    if request.method=='POST':
        try:
            with closing(connect()) as db:
                c=db.cursor()
                if request.form.get('action')=='publish':
                    c.execute('EXEC dbo.PublishResults ?,?',session['uid'],oid)
                    flash('Results published successfully.','success')
                else:
                    version=bytes.fromhex(val('version',16))
                    if len(version)!=8: raise ValueError('Invalid record version. Reload the page.')
                    attended=number('attended',0,10000); total=number('total_classes',0,10000)
                    if attended>total: raise ValueError('Attended classes cannot exceed total classes.')
                    c.execute('EXEC dbo.SaveMarks ?,?,?,?,?,?,?,?,?',session['uid'],oid,number('enrollment_id',1),version,number('midterm',0,30),number('final_exam',0,50),number('internal_marks',0,20),attended,total)
                    flash('Marks and attendance saved.','success')
        except ValueError as exc: flash(str(exc),'error')
        except pyodbc.Error as exc: flash(db_error(exc),'error')
        return redirect(url_for('offering',oid=oid))
    try:
        with closing(connect()) as db:
            c=db.cursor()
            info=rows(c,'SELECT o.*,c.CourseName,s.SemesterName FROM Offerings o JOIN Courses c ON c.CourseID=o.CourseID JOIN Semesters s ON s.SemesterID=o.SemesterID WHERE o.OfferingID=? AND o.FacultyID=?',oid,session['uid'])
            if not info: abort(403)
            records=rows(c,'SELECT e.*,s.RollNumber,u.FullName,r.TotalMarks,r.Grade FROM Enrollments e JOIN Students s ON s.StudentID=e.StudentID JOIN Users u ON u.UserID=s.StudentID LEFT JOIN Results r ON r.EnrollmentID=e.EnrollmentID WHERE e.OfferingID=? ORDER BY s.RollNumber',oid)
            for r in records: r['VersionHex']=bytes(r['VersionStamp']).hex()
        return render_template('offering.html',info=info[0],records=records)
    except pyodbc.Error as exc:
        flash(db_error(exc),'error'); return render_template('error.html'),503

@app.get('/student')
@role_required('Student')
def student():
    try:
        with closing(connect()) as db:
            c=db.cursor()
            profile=rows(c,'SELECT RollNumber,Program FROM Students WHERE StudentID=?',session['uid'])
            if not profile: abort(403)
            data=rows(c,'SELECT c.CourseID,c.CourseName,s.SemesterName,o.Published,CASE WHEN o.Published=1 THEN e.Midterm END AS Midterm,CASE WHEN o.Published=1 THEN e.FinalExam END AS FinalExam,CASE WHEN o.Published=1 THEN e.InternalMarks END AS InternalMarks,CASE WHEN o.Published=1 THEN e.Attended END AS Attended,CASE WHEN o.Published=1 THEN e.TotalClasses END AS TotalClasses,r.TotalMarks,r.Grade FROM Enrollments e JOIN Offerings o ON o.OfferingID=e.OfferingID JOIN Courses c ON c.CourseID=o.CourseID JOIN Semesters s ON s.SemesterID=o.SemesterID LEFT JOIN Results r ON r.EnrollmentID=e.EnrollmentID AND o.Published=1 WHERE e.StudentID=? ORDER BY s.SemesterID DESC,c.CourseID',session['uid'])
        semesters=list(dict.fromkeys(x['SemesterName'] for x in data))
        return render_template('student.html',profile=profile[0],records=data,semesters=semesters)
    except pyodbc.Error as exc:
        flash(db_error(exc),'error'); return render_template('error.html'),503

@app.errorhandler(403)
def forbidden(_): return render_template('error.html',message='Access denied. Your account does not have permission for this page.'),403

@app.errorhandler(400)
def bad_request(_): return render_template('error.html',message='Invalid form request. Reload the page and try again.'),400

if __name__=='__main__':
    app.run(host='127.0.0.1',port=5000,debug=False)
