"""
BMSConnect – Flask Backend
Runs locally with SQLite. Deployable to Render (free tier).
Data directory is configurable via DATA_DIR env var for persistent disk on Render Starter+.
"""
import os
import sqlite3
import json
from datetime import datetime, date, timedelta
from functools import wraps
from flask import Flask, request, jsonify, session, send_from_directory, render_template
from flask_cors import CORS
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

# ──────────────────────────────────────────────
# App Configuration
# ──────────────────────────────────────────────
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# DATA_DIR: use a persistent disk mount on Render Starter+, or BASE_DIR locally / free tier.
DATA_DIR      = os.environ.get('DATA_DIR', BASE_DIR)
DB_PATH       = os.path.join(DATA_DIR, 'bmsconnect.db')
UPLOAD_FOLDER = os.path.join(DATA_DIR, 'uploads')
NOTES_FOLDER  = os.path.join(BASE_DIR, 'resources', 'notes')  # bundled with code
ALLOWED_EXT   = {'pdf', 'png', 'jpg', 'jpeg', 'docx', 'xlsx', 'txt', 'zip'}

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(NOTES_FOLDER, exist_ok=True)

app = Flask(__name__, template_folder='templates', static_folder='static')
app.secret_key = os.environ.get('SECRET_KEY', 'bmsconnect-dev-secret-change-in-prod')
app.config['MAX_CONTENT_LENGTH'] = 25 * 1024 * 1024  # 25 MB

# Session cookies: secure=True in production (HTTPS), lax SameSite for cross-origin previews.
IS_PROD = os.environ.get('FLASK_ENV') == 'production'
app.config.update(
    SESSION_COOKIE_SECURE=IS_PROD,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE='Lax',
)

# Allow Render preview URL + localhost in CORS.
_raw_origins = os.environ.get(
    'ALLOWED_ORIGINS',
    'http://localhost:5000,http://127.0.0.1:5000'
)
_origins = [o.strip() for o in _raw_origins.split(',') if o.strip()]
CORS(app, supports_credentials=True, origins=_origins)

# ──────────────────────────────────────────────
# Bootstrap DB on import (runs under gunicorn too)
# ──────────────────────────────────────────────
from seed import init_db as _init_db
_init_db()

# ──────────────────────────────────────────────
# Database helpers
# ──────────────────────────────────────────────
def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn

def query(sql, args=(), one=False):
    conn = get_db()
    cur = conn.execute(sql, args)
    rv = cur.fetchall()
    conn.close()
    return (rv[0] if rv else None) if one else rv

def execute(sql, args=()):
    conn = get_db()
    cur = conn.execute(sql, args)
    conn.commit()
    last_id = cur.lastrowid
    conn.close()
    return last_id

def row2dict(row):
    if row is None: return None
    return dict(row)

def rows2list(rows):
    return [dict(r) for r in rows]

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXT

# ──────────────────────────────────────────────
# Auth decorators
# ──────────────────────────────────────────────
def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            return jsonify({'error': 'Authentication required'}), 401
        return f(*args, **kwargs)
    return decorated

def role_required(*roles):
    def decorator(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            if 'user_id' not in session:
                return jsonify({'error': 'Authentication required'}), 401
            if session.get('role') not in roles:
                return jsonify({'error': 'Access denied'}), 403
            return f(*args, **kwargs)
        return decorated
    return decorator

# ──────────────────────────────────────────────
# Auth routes
# ──────────────────────────────────────────────
@app.route('/api/login', methods=['POST'])
def login():
    data = request.get_json() or {}
    email = (data.get('email') or '').strip().lower()
    password = data.get('password') or ''

    user = query('SELECT * FROM users WHERE LOWER(email)=? AND is_active=1', (email,), one=True)
    if not user:
        return jsonify({'error': 'No active account found with this email.'}), 401

    if not check_password_hash(user['password_hash'], password):
        return jsonify({'error': 'Incorrect password. Please try again.'}), 401

    session.clear()
    session['user_id'] = user['id']
    session['email']   = user['email']
    session['role']    = user['role']

    # Fetch role-specific profile
    profile = {}
    role = user['role']
    if role == 'student':
        s = query('SELECT * FROM students WHERE user_id=?', (user['id'],), one=True)
        if s: profile = dict(s)
    elif role == 'teacher':
        t = query('SELECT * FROM teachers WHERE user_id=?', (user['id'],), one=True)
        if t: profile = dict(t)
    elif role == 'admin':
        a = query('SELECT * FROM admins WHERE user_id=?', (user['id'],), one=True)
        if a: profile = dict(a)

    execute('UPDATE users SET last_login=? WHERE id=?', (datetime.utcnow().isoformat(), user['id']))

    return jsonify({'success': True, 'role': role, 'profile': profile})

@app.route('/api/logout', methods=['POST'])
def logout():
    session.clear()
    return jsonify({'success': True})

@app.route('/api/me', methods=['GET'])
def me():
    if 'user_id' not in session:
        return jsonify({'authenticated': False}), 200
    user = query('SELECT id,email,role,is_active FROM users WHERE id=?', (session['user_id'],), one=True)
    if not user or not user['is_active']:
        session.clear()
        return jsonify({'authenticated': False}), 200

    profile = {}
    if user['role'] == 'student':
        s = query('SELECT * FROM students WHERE user_id=?', (user['id'],), one=True)
        if s: profile = dict(s)
    elif user['role'] == 'teacher':
        t = query('SELECT * FROM teachers WHERE user_id=?', (user['id'],), one=True)
        if t: profile = dict(t)
    elif user['role'] == 'admin':
        a = query('SELECT * FROM admins WHERE user_id=?', (user['id'],), one=True)
        if a: profile = dict(a)

    return jsonify({'authenticated': True, 'role': user['role'], 'profile': profile})

@app.route('/api/student/change-password', methods=['POST'])
@role_required('student')
def student_change_password():
    data = request.get_json() or {}

    current_password = data.get('current_password', '')
    new_password = data.get('new_password', '')
    confirm_password = data.get('confirm_password', '')

    if not current_password or not new_password or not confirm_password:
        return jsonify({'error': 'All password fields are required.'}), 400

    if new_password != confirm_password:
        return jsonify({'error': 'New passwords do not match.'}), 400

    if len(new_password) < 8:
        return jsonify({'error': 'New password must be at least 8 characters.'}), 400

    user = query(
        'SELECT password_hash FROM users WHERE id=?',
        (session['user_id'],),
        one=True
    )

    if not user or not check_password_hash(user['password_hash'], current_password):
        return jsonify({'error': 'Current password is incorrect.'}), 400

    new_hash = generate_password_hash(new_password)

    execute(
        'UPDATE users SET password_hash=? WHERE id=?',
        (new_hash, session['user_id'])
    )

    return jsonify({
        'success': True,
        'message': 'Password changed successfully.'
    })

# ──────────────────────────────────────────────
# STUDENT routes
# ──────────────────────────────────────────────
@app.route('/api/student/profile', methods=['GET'])
@role_required('student')
def student_profile():
    s = query('SELECT * FROM students WHERE user_id=?', (session['user_id'],), one=True)
    if not s: return jsonify({'error': 'Profile not found'}), 404
    result = dict(s)
    # proctor name
    if s['proctor_id']:
        t = query('SELECT full_name FROM teachers WHERE teacher_id=?', (s['proctor_id'],), one=True)
        result['proctor_name'] = t['full_name'] if t else ''
    return jsonify(result)

@app.route('/api/student/courses', methods=['GET'])
@role_required('student')
def student_courses():
    s = query('SELECT usn,section_id FROM students WHERE user_id=?', (session['user_id'],), one=True)
    if not s: return jsonify([])
    rows = query('''
        SELECT e.course_code, c.course_title, c.category, c.credits, c.hours_per_week, c.ltp,
               t.full_name as teacher_name, ca.teacher_id
        FROM enrollments e
        JOIN courses c ON e.course_code = c.course_code
        LEFT JOIN course_allocations ca ON ca.course_code=e.course_code AND ca.section_id=e.section_id
        LEFT JOIN teachers t ON t.teacher_id = ca.teacher_id
        WHERE e.usn=?
    ''', (s['usn'],))
    return jsonify(rows2list(rows))

@app.route('/api/student/attendance', methods=['GET'])
@role_required('student')
def student_attendance():
    s = query('SELECT usn,section_id FROM students WHERE user_id=?', (session['user_id'],), one=True)
    if not s: return jsonify([])
    rows = query('''
        SELECT e.course_code, c.course_title,
               COUNT(CASE WHEN a.status='present' OR a.status='od' THEN 1 END) as attended,
               COUNT(a.id) as total_marked
        FROM enrollments e
        JOIN courses c ON e.course_code=c.course_code
        LEFT JOIN attendance a ON a.usn=e.usn AND a.course_code=e.course_code
        WHERE e.usn=?
        GROUP BY e.course_code, c.course_title
    ''', (s['usn'],))
    result = []
    for r in rows:
        d = dict(r)
        d['percentage'] = round(d['attended']/d['total_marked']*100,1) if d['total_marked'] > 0 else 0
        result.append(d)
    return jsonify(result)

@app.route('/api/student/attendance/detail/<course_code>', methods=['GET'])
@role_required('student')
def student_attendance_detail(course_code):
    s = query('SELECT usn FROM students WHERE user_id=?', (session['user_id'],), one=True)
    if not s: return jsonify([])
    rows = query('SELECT date, status FROM attendance WHERE usn=? AND course_code=? ORDER BY date', (s['usn'], course_code))
    return jsonify(rows2list(rows))

@app.route('/api/student/marks', methods=['GET'])
@role_required('student')
def student_marks():
    s = query('SELECT usn FROM students WHERE user_id=?', (session['user_id'],), one=True)
    if not s: return jsonify([])
    rows = query('''
        SELECT m.course_code, c.course_title, m.component, m.max_marks, m.obtained_marks, m.published
        FROM cie_marks m
        JOIN courses c ON c.course_code=m.course_code
        WHERE m.usn=? AND m.published=1
        ORDER BY m.course_code, m.component
    ''', (s['usn'],))
    return jsonify(rows2list(rows))

@app.route('/api/student/assignments', methods=['GET'])
@role_required('student')
def student_assignments():
    s = query('SELECT usn, section_id FROM students WHERE user_id=?', (session['user_id'],), one=True)
    if not s: return jsonify([])
    rows = query('''
        SELECT a.assignment_id, a.course_code, c.course_title, a.title, a.description, a.due_date,
               a.max_marks, t.full_name as teacher_name,
               sub.submission_id, sub.status as submission_status, sub.submitted_at,
               sub.marks_obtained, sub.feedback
        FROM assignments a
        JOIN courses c ON c.course_code=a.course_code
        JOIN teachers t ON t.teacher_id=a.teacher_id
        LEFT JOIN submissions sub ON sub.assignment_id=a.assignment_id AND sub.usn=?
        WHERE a.section_id=? AND a.is_active=1
        ORDER BY a.due_date
    ''', (s['usn'], s['section_id']))
    return jsonify(rows2list(rows))

@app.route('/api/student/assignments/<int:aid>/submit', methods=['POST'])
@role_required('student')
def submit_assignment(aid):
    s = query('SELECT usn FROM students WHERE user_id=?', (session['user_id'],), one=True)
    if not s: return jsonify({'error':'Not found'}), 404
    
    # Check if already submitted
    existing = query('SELECT submission_id, submitted_at FROM submissions WHERE assignment_id=? AND usn=?', (aid, s['usn']), one=True)
    
    # Determine if late
    asgn = query('SELECT due_date FROM assignments WHERE assignment_id=?', (aid,), one=True)
    is_late = False
    if asgn and asgn['due_date']:
        is_late = date.today() > date.fromisoformat(str(asgn['due_date']))
    
    text_resp = request.form.get('submission_text','')
    link_url  = request.form.get('link_url','')
    file_path = ''

    if 'file' in request.files:
        f = request.files['file']
        if f and allowed_file(f.filename):
            fname = secure_filename(f.filename)
            fname = f"{s['usn']}_{aid}_{fname}"
            fpath = os.path.join(UPLOAD_FOLDER, fname)
            f.save(fpath)
            file_path = fname

    status = 'late' if is_late else 'submitted'
    
    if existing:
        execute('''UPDATE submissions SET submission_text=?, link_url=?, file_path=?, status=?, submitted_at=?
                   WHERE assignment_id=? AND usn=?''',
                (text_resp, link_url, file_path or existing['submission_id'], status, datetime.utcnow().isoformat(), aid, s['usn']))
        return jsonify({'success': True, 'status': status, 'updated': True})
    else:
        execute('''INSERT INTO submissions (assignment_id, usn, submission_text, link_url, file_path, status, submitted_at)
                   VALUES (?,?,?,?,?,?,?)''',
                (aid, s['usn'], text_resp, link_url, file_path, status, datetime.utcnow().isoformat()))
        return jsonify({'success': True, 'status': status})

@app.route('/api/student/activity', methods=['GET'])
@role_required('student')
def student_activity():
    s = query('SELECT usn FROM students WHERE user_id=?', (session['user_id'],), one=True)
    if not s: return jsonify({'activities':[],'total':0})
    rows = query('SELECT * FROM activity_points WHERE usn=? ORDER BY activity_date DESC', (s['usn'],))
    total = sum(r['points'] for r in rows)
    return jsonify({'activities': rows2list(rows), 'total': total})

@app.route('/api/student/activity', methods=['POST'])
@role_required('student')
def add_student_activity():
    s = query('SELECT usn FROM students WHERE user_id=?', (session['user_id'],), one=True)
    if not s: return jsonify({'error':'Not found'}), 404
    name   = request.form.get('activity_name','').strip()
    points = int(request.form.get('points', 0) or 0)
    adate  = request.form.get('activity_date','')
    cert_path = ''
    if 'certificate' in request.files:
        f = request.files['certificate']
        if f and allowed_file(f.filename):
            fname = secure_filename(f.filename)
            fname = f"{s['usn']}_cert_{fname}"
            f.save(os.path.join(UPLOAD_FOLDER, fname))
            cert_path = fname
    if not name:
        return jsonify({'error':'Activity name required'}), 400
    execute('INSERT INTO activity_points (usn,activity_name,points,activity_date,certificate_path) VALUES (?,?,?,?,?)',
            (s['usn'], name, points, adate, cert_path))
    return jsonify({'success': True})

@app.route('/api/student/activity/<int:aid>', methods=['DELETE'])
@role_required('student')
def delete_student_activity(aid):
    s = query('SELECT usn FROM students WHERE user_id=?', (session['user_id'],), one=True)
    if not s: return jsonify({'error':'Not found'}), 404
    execute('DELETE FROM activity_points WHERE activity_id=? AND usn=?', (aid, s['usn']))
    return jsonify({'success': True})

@app.route('/api/student/dashboard', methods=['GET'])
@role_required('student')
def student_dashboard():
    s = query('SELECT usn, section_id, full_name FROM students WHERE user_id=?', (session['user_id'],), one=True)
    if not s: return jsonify({'error':'Not found'}), 404
    
    # Attendance summary
    att = query('''
        SELECT COUNT(CASE WHEN a.status IN ('present','od') THEN 1 END) as attended,
               COUNT(a.id) as total
        FROM attendance a
        WHERE a.usn=?
    ''', (s['usn'],), one=True)
    overall_att = round(att['attended']/att['total']*100, 1) if att and att['total'] else 0

    # Pending assignments
    pending = query('''
        SELECT COUNT(*) as cnt FROM assignments a
        WHERE a.section_id=? AND a.is_active=1
        AND NOT EXISTS (SELECT 1 FROM submissions sub WHERE sub.assignment_id=a.assignment_id AND sub.usn=?)
        AND (a.due_date IS NULL OR a.due_date >= date('now'))
    ''', (s['section_id'], s['usn']), one=True)

    # Activity points
    pts = query('SELECT SUM(points) as total FROM activity_points WHERE usn=?', (s['usn'],), one=True)

    # Upcoming assignments (next 7 days)
    upcoming = query('''
        SELECT a.title, c.course_title, a.due_date
        FROM assignments a JOIN courses c ON c.course_code=a.course_code
        WHERE a.section_id=? AND a.is_active=1
        AND NOT EXISTS (SELECT 1 FROM submissions sub WHERE sub.assignment_id=a.assignment_id AND sub.usn=?)
        AND a.due_date BETWEEN date('now') AND date('now','+7 days')
        ORDER BY a.due_date LIMIT 5
    ''', (s['section_id'], s['usn']))

    # Recent announcements
    ann = query('''
        SELECT title, body, posted_at, posted_by FROM announcements
        WHERE is_active=1 AND (audience='all' OR audience='students' OR (audience='section' AND target_section=?))
        ORDER BY posted_at DESC LIMIT 5
    ''', (s['section_id'],))

    # Per-course attendance snapshot
    att_snap = query('''
        SELECT e.course_code, c.course_title,
               COUNT(CASE WHEN a.status IN ('present','od') THEN 1 END) as attended,
               COUNT(a.id) as total
        FROM enrollments e
        JOIN courses c ON c.course_code=e.course_code
        LEFT JOIN attendance a ON a.usn=e.usn AND a.course_code=e.course_code
        WHERE e.usn=?
        GROUP BY e.course_code, c.course_title
    ''', (s['usn'],))
    snap_list = []
    for r in att_snap:
        d = dict(r)
        d['percentage'] = round(d['attended']/d['total']*100,1) if d['total'] else 0
        snap_list.append(d)

    return jsonify({
        'name': s['full_name'],
        'section': s['section_id'],
        'overall_attendance': overall_att,
        'pending_assignments': pending['cnt'] if pending else 0,
        'activity_points': pts['total'] if pts and pts['total'] else 0,
        'upcoming_assignments': rows2list(upcoming),
        'announcements': rows2list(ann),
        'attendance_snapshot': snap_list
    })

# ──────────────────────────────────────────────
# TEACHER routes
# ──────────────────────────────────────────────
def get_teacher(user_id):
    return query('SELECT * FROM teachers WHERE user_id=?', (user_id,), one=True)

@app.route('/api/teacher/profile', methods=['GET'])
@role_required('teacher')
def teacher_profile():
    t = get_teacher(session['user_id'])
    if not t: return jsonify({'error':'Not found'}), 404
    return jsonify(dict(t))

@app.route('/api/teacher/my-classes', methods=['GET'])
@role_required('teacher')
def teacher_classes():
    t = get_teacher(session['user_id'])
    if not t: return jsonify([])
    rows = query('''
        SELECT ca.section_id, s.section_name, ca.course_code, c.course_title, c.category, c.credits,
               (SELECT COUNT(*) FROM students st WHERE st.section_id=ca.section_id) as strength
        FROM course_allocations ca
        JOIN sections s ON s.section_id=ca.section_id
        JOIN courses c ON c.course_code=ca.course_code
        WHERE ca.teacher_id=?
        ORDER BY ca.section_id, ca.course_code
    ''', (t['teacher_id'],))
    return jsonify(rows2list(rows))

@app.route('/api/teacher/students/<section_id>', methods=['GET'])
@role_required('teacher')
def teacher_section_students(section_id):
    t = get_teacher(session['user_id'])
    if not t: return jsonify({'error':'Access denied'}), 403
    # Verify teacher has a class in this section
    alloc = query('SELECT 1 FROM course_allocations WHERE teacher_id=? AND section_id=?', (t['teacher_id'], section_id), one=True)
    if not alloc: return jsonify({'error':'Not assigned to this section'}), 403
    rows = query('SELECT usn, full_name, email, phone, proctor_id FROM students WHERE section_id=? ORDER BY usn', (section_id,))
    return jsonify(rows2list(rows))

@app.route('/api/teacher/attendance/mark', methods=['POST'])
@role_required('teacher')
def teacher_mark_attendance():
    t = get_teacher(session['user_id'])
    if not t: return jsonify({'error':'Not found'}), 404
    data = request.get_json() or {}
    section_id  = data.get('section_id')
    course_code = data.get('course_code')
    att_date    = data.get('date', date.today().isoformat())
    records     = data.get('records', [])  # [{usn, status}]

    # Verify allocation
    alloc = query('SELECT 1 FROM course_allocations WHERE teacher_id=? AND section_id=? AND course_code=?',
                  (t['teacher_id'], section_id, course_code), one=True)
    if not alloc: return jsonify({'error':'Not authorized for this class'}), 403

    for rec in records:
        usn    = rec.get('usn')
        status = rec.get('status','absent')
        if usn:
            execute('''INSERT INTO attendance (usn, course_code, section_id, date, status, marked_by)
                       VALUES (?,?,?,?,?,?)
                       ON CONFLICT(usn, course_code, date) DO UPDATE SET status=excluded.status, marked_by=excluded.marked_by''',
                    (usn, course_code, section_id, att_date, status, t['teacher_id']))
    return jsonify({'success': True, 'marked': len(records)})

@app.route('/api/teacher/attendance/report', methods=['GET'])
@role_required('teacher')
def teacher_attendance_report():
    t = get_teacher(session['user_id'])
    if not t: return jsonify([])
    section_id  = request.args.get('section_id')
    course_code = request.args.get('course_code')
    if not section_id or not course_code:
        return jsonify({'error':'section_id and course_code required'}), 400
    # Verify
    alloc = query('SELECT 1 FROM course_allocations WHERE teacher_id=? AND section_id=? AND course_code=?',
                  (t['teacher_id'], section_id, course_code), one=True)
    if not alloc: return jsonify({'error':'Not authorized'}), 403

    rows = query('''
        SELECT s.usn, s.full_name,
               COUNT(CASE WHEN a.status IN ('present','od') THEN 1 END) as attended,
               COUNT(a.id) as total_classes
        FROM students s
        LEFT JOIN attendance a ON a.usn=s.usn AND a.course_code=?
        WHERE s.section_id=?
        GROUP BY s.usn, s.full_name
        ORDER BY s.usn
    ''', (course_code, section_id))
    result = []
    for r in rows:
        d = dict(r)
        d['percentage'] = round(d['attended']/d['total_classes']*100,1) if d['total_classes'] else 0
        result.append(d)
    return jsonify(result)

@app.route('/api/teacher/attendance/dates', methods=['GET'])
@role_required('teacher')
def teacher_attendance_dates():
    t = get_teacher(session['user_id'])
    if not t: return jsonify([])
    section_id  = request.args.get('section_id')
    course_code = request.args.get('course_code')
    rows = query('''SELECT DISTINCT date FROM attendance WHERE course_code=? AND section_id=? ORDER BY date''',
                 (course_code, section_id))
    return jsonify([r['date'] for r in rows])

@app.route('/api/teacher/marks/entry', methods=['POST'])
@role_required('teacher')
def teacher_enter_marks():
    t = get_teacher(session['user_id'])
    if not t: return jsonify({'error':'Not found'}), 404
    data = request.get_json() or {}
    course_code = data.get('course_code')
    section_id  = data.get('section_id')
    component   = data.get('component')
    max_marks   = float(data.get('max_marks', 50))
    records     = data.get('records', [])  # [{usn, obtained}]
    publish     = data.get('publish', False)

    alloc = query('SELECT 1 FROM course_allocations WHERE teacher_id=? AND section_id=? AND course_code=?',
                  (t['teacher_id'], section_id, course_code), one=True)
    if not alloc: return jsonify({'error':'Not authorized'}), 403

    for rec in records:
        usn = rec.get('usn')
        obtained = rec.get('obtained')
        if usn is not None and obtained is not None:
            execute('''INSERT INTO cie_marks (usn, course_code, component, max_marks, obtained_marks, entered_by, published)
                       VALUES (?,?,?,?,?,?,?)
                       ON CONFLICT(usn, course_code, component) DO UPDATE SET
                       obtained_marks=excluded.obtained_marks, max_marks=excluded.max_marks,
                       entered_by=excluded.entered_by, published=excluded.published, entered_at=CURRENT_TIMESTAMP''',
                    (usn, course_code, component, max_marks, obtained, t['teacher_id'], 1 if publish else 0))
    return jsonify({'success': True, 'entries': len(records)})

@app.route('/api/teacher/marks/publish', methods=['POST'])
@role_required('teacher')
def teacher_publish_marks():
    t = get_teacher(session['user_id'])
    if not t: return jsonify({'error':'Not found'}), 404
    data = request.get_json() or {}
    course_code = data.get('course_code')
    component   = data.get('component')
    section_id  = data.get('section_id')
    alloc = query('SELECT 1 FROM course_allocations WHERE teacher_id=? AND section_id=? AND course_code=?',
                  (t['teacher_id'], section_id, course_code), one=True)
    if not alloc: return jsonify({'error':'Not authorized'}), 403
    execute('''UPDATE cie_marks SET published=1 WHERE course_code=? AND component=?
               AND usn IN (SELECT usn FROM students WHERE section_id=?)''',
            (course_code, component, section_id))
    return jsonify({'success': True})

@app.route('/api/teacher/marks/view', methods=['GET'])
@role_required('teacher')
def teacher_view_marks():
    t = get_teacher(session['user_id'])
    if not t: return jsonify([])
    course_code = request.args.get('course_code')
    section_id  = request.args.get('section_id')
    rows = query('''
        SELECT s.usn, s.full_name, m.component, m.max_marks, m.obtained_marks, m.published
        FROM students s
        LEFT JOIN cie_marks m ON m.usn=s.usn AND m.course_code=?
        WHERE s.section_id=?
        ORDER BY s.usn, m.component
    ''', (course_code, section_id))
    return jsonify(rows2list(rows))

@app.route('/api/teacher/assignments', methods=['GET'])
@role_required('teacher')
def teacher_get_assignments():
    t = get_teacher(session['user_id'])
    if not t: return jsonify([])
    rows = query('''
        SELECT a.*, c.course_title,
               (SELECT COUNT(*) FROM submissions sub WHERE sub.assignment_id=a.assignment_id) as submission_count
        FROM assignments a
        JOIN courses c ON c.course_code=a.course_code
        WHERE a.teacher_id=?
        ORDER BY a.created_at DESC
    ''', (t['teacher_id'],))
    return jsonify(rows2list(rows))

@app.route('/api/teacher/assignments', methods=['POST'])
@role_required('teacher')
def teacher_create_assignment():
    t = get_teacher(session['user_id'])
    if not t: return jsonify({'error':'Not found'}), 404
    data = request.get_json() or {}
    course_code = data.get('course_code')
    section_id  = data.get('section_id')
    title       = (data.get('title') or '').strip()
    desc        = data.get('description','')
    due_date    = data.get('due_date','')
    max_marks   = float(data.get('max_marks', 10))
    if not all([course_code, section_id, title]):
        return jsonify({'error':'course_code, section_id and title are required'}), 400
    alloc = query('SELECT 1 FROM course_allocations WHERE teacher_id=? AND section_id=? AND course_code=?',
                  (t['teacher_id'], section_id, course_code), one=True)
    if not alloc: return jsonify({'error':'Not authorized'}), 403
    aid = execute('INSERT INTO assignments (course_code,section_id,teacher_id,title,description,due_date,max_marks) VALUES (?,?,?,?,?,?,?)',
                  (course_code, section_id, t['teacher_id'], title, desc, due_date, max_marks))
    return jsonify({'success': True, 'assignment_id': aid})

@app.route('/api/teacher/assignments/<int:aid>', methods=['PUT'])
@role_required('teacher')
def teacher_update_assignment(aid):
    t = get_teacher(session['user_id'])
    if not t: return jsonify({'error':'Not found'}), 404
    data = request.get_json() or {}
    # Verify ownership
    asgn = query('SELECT teacher_id FROM assignments WHERE assignment_id=?', (aid,), one=True)
    if not asgn or asgn['teacher_id'] != t['teacher_id']:
        return jsonify({'error':'Not authorized'}), 403
    execute('''UPDATE assignments SET title=COALESCE(?,title), description=COALESCE(?,description),
               due_date=COALESCE(?,due_date), max_marks=COALESCE(?,max_marks), is_active=COALESCE(?,is_active)
               WHERE assignment_id=?''',
            (data.get('title'), data.get('description'), data.get('due_date'),
             data.get('max_marks'), data.get('is_active'), aid))
    return jsonify({'success': True})

@app.route('/api/teacher/assignments/<int:aid>/submissions', methods=['GET'])
@role_required('teacher')
def teacher_view_submissions(aid):
    t = get_teacher(session['user_id'])
    if not t: return jsonify({'error':'Not found'}), 404
    asgn = query('SELECT teacher_id,section_id FROM assignments WHERE assignment_id=?', (aid,), one=True)
    if not asgn or asgn['teacher_id'] != t['teacher_id']:
        return jsonify({'error':'Not authorized'}), 403
    rows = query('''
        SELECT sub.*, s.full_name, s.usn, s.section_id
        FROM students s
        JOIN enrollments e ON e.usn=s.usn AND e.course_code=(SELECT course_code FROM assignments WHERE assignment_id=?)
        LEFT JOIN submissions sub ON sub.usn=s.usn AND sub.assignment_id=?
        WHERE s.section_id=?
        ORDER BY s.usn
    ''', (aid, aid, asgn['section_id']))
    return jsonify(rows2list(rows))

@app.route('/api/teacher/submissions/<int:sid>/evaluate', methods=['POST'])
@role_required('teacher')
def teacher_evaluate_submission(sid):
    t = get_teacher(session['user_id'])
    if not t: return jsonify({'error':'Not found'}), 404
    data = request.get_json() or {}
    marks    = data.get('marks_obtained')
    feedback = data.get('feedback','')
    execute('''UPDATE submissions SET marks_obtained=?, feedback=?, status='evaluated',
               evaluated_by=?, evaluated_at=CURRENT_TIMESTAMP WHERE submission_id=?''',
            (marks, feedback, t['teacher_id'], sid))
    return jsonify({'success': True})

@app.route('/api/teacher/resources', methods=['GET'])
@role_required('teacher')
def teacher_get_resources():
    t = get_teacher(session['user_id'])
    if not t: return jsonify([])
    # Get courses the teacher teaches
    courses = query('SELECT DISTINCT course_code FROM course_allocations WHERE teacher_id=?', (t['teacher_id'],))
    course_codes = [r['course_code'] for r in courses]
    if not course_codes: return jsonify([])
    placeholders = ','.join(['?' for _ in course_codes])
    rows = query(f'SELECT * FROM resources WHERE course_code IN ({placeholders}) ORDER BY course_code, resource_type',
                 tuple(course_codes))
    return jsonify(rows2list(rows))

@app.route('/api/teacher/resources', methods=['POST'])
@role_required('teacher')
def teacher_upload_resource():
    t = get_teacher(session['user_id'])
    if not t: return jsonify({'error':'Not found'}), 404
    course_code   = request.form.get('course_code','')
    title         = request.form.get('title','').strip()
    resource_type = request.form.get('resource_type','notes')
    unit_number   = request.form.get('unit_number')
    topic         = request.form.get('topic','')
    ext_url       = request.form.get('external_url','')
    file_path = ''
    if 'file' in request.files:
        f = request.files['file']
        if f and allowed_file(f.filename):
            fname = secure_filename(f.filename)
            fname = f"{course_code}_{fname}"
            f.save(os.path.join(NOTES_FOLDER, fname))
            file_path = fname
    if not title: return jsonify({'error':'Title required'}), 400
    execute('''INSERT INTO resources (course_code,title,resource_type,unit_number,topic,file_path,external_url,uploaded_by)
               VALUES (?,?,?,?,?,?,?,?)''',
            (course_code, title, resource_type, unit_number, topic, file_path, ext_url, t['teacher_id']))
    return jsonify({'success': True})

@app.route('/api/teacher/announcements', methods=['POST'])
@role_required('teacher')
def teacher_post_announcement():
    t = get_teacher(session['user_id'])
    if not t: return jsonify({'error':'Not found'}), 404
    data = request.get_json() or {}
    title    = (data.get('title') or '').strip()
    body     = data.get('body','')
    audience = data.get('audience','students')
    target_section = data.get('target_section','')
    target_course  = data.get('target_course','')
    if not title: return jsonify({'error':'Title required'}), 400
    execute('''INSERT INTO announcements (title,body,audience,target_section,target_course,posted_by,posted_by_role)
               VALUES (?,?,?,?,?,?,?)''',
            (title, body, audience, target_section, target_course, t['full_name'], 'teacher'))
    return jsonify({'success': True})

@app.route('/api/teacher/dashboard', methods=['GET'])
@role_required('teacher')
def teacher_dashboard():
    t = get_teacher(session['user_id'])
    if not t: return jsonify({'error':'Not found'}), 404
    # Class summary
    classes = query('''
        SELECT ca.section_id, ca.course_code, c.course_title,
               (SELECT COUNT(*) FROM students st WHERE st.section_id=ca.section_id) as strength
        FROM course_allocations ca JOIN courses c ON c.course_code=ca.course_code
        WHERE ca.teacher_id=?
    ''', (t['teacher_id'],))
    # Pending evaluations
    pending_eval = query('''
        SELECT COUNT(*) as cnt FROM submissions sub
        JOIN assignments a ON a.assignment_id=sub.assignment_id
        WHERE a.teacher_id=? AND sub.status IN ('submitted','late')
    ''', (t['teacher_id'],), one=True)
    # Active assignments
    active_asgn = query('''
        SELECT COUNT(*) as cnt FROM assignments WHERE teacher_id=? AND is_active=1
    ''', (t['teacher_id'],), one=True)
    return jsonify({
        'name': t['full_name'],
        'teacher_id': t['teacher_id'],
        'classes': rows2list(classes),
        'pending_evaluations': pending_eval['cnt'] if pending_eval else 0,
        'active_assignments': active_asgn['cnt'] if active_asgn else 0
    })

# ──────────────────────────────────────────────
# ADMIN routes
# ──────────────────────────────────────────────
def get_admin(user_id):
    return query('SELECT * FROM admins WHERE user_id=?', (user_id,), one=True)

@app.route('/api/admin/dashboard', methods=['GET'])
@role_required('admin')
def admin_dashboard():
    total_students = query('SELECT COUNT(*) as c FROM students WHERE account_status="Active"', one=True)
    total_teachers = query('SELECT COUNT(*) as c FROM teachers WHERE is_active=1', one=True)
    total_courses  = query('SELECT COUNT(*) as c FROM courses', one=True)
    total_sections = query('SELECT COUNT(*) as c FROM sections', one=True)
    pending_evals  = query('SELECT COUNT(*) as c FROM submissions WHERE status IN ("submitted","late")', one=True)
    upcoming_events = query('''SELECT * FROM academic_events WHERE event_date >= date('now')
                               ORDER BY event_date LIMIT 5''')
    return jsonify({
        'stats': {
            'students': total_students['c'] if total_students else 0,
            'teachers': total_teachers['c'] if total_teachers else 0,
            'courses': total_courses['c'] if total_courses else 0,
            'sections': total_sections['c'] if total_sections else 0,
            'pending_evaluations': pending_evals['c'] if pending_evals else 0
        },
        'upcoming_events': rows2list(upcoming_events)
    })

# -- Student Management
@app.route('/api/admin/students', methods=['GET'])
@role_required('admin')
def admin_list_students():
    rows = query('''SELECT s.*, u.email as login_email, u.is_active as login_active
                    FROM students s LEFT JOIN users u ON u.id=s.user_id ORDER BY s.usn''')
    return jsonify(rows2list(rows))

@app.route('/api/admin/students', methods=['POST'])
@role_required('admin')
def admin_add_student():
    data = request.get_json() or {}
    usn      = (data.get('usn') or '').strip().upper()
    name     = (data.get('full_name') or '').strip()
    email    = (data.get('email') or '').strip().lower()
    section  = data.get('section_id','')
    phone    = data.get('phone','')
    proctor  = data.get('proctor_id','')
    batch    = data.get('batch','2024-2028')
    password = data.get('password', 'Student@123')

    if not all([usn, name, email, section]):
        return jsonify({'error':'USN, name, email and section are required'}), 400

    # Check duplicates
    ex = query('SELECT usn FROM students WHERE usn=?', (usn,), one=True)
    if ex: return jsonify({'error':'USN already exists'}), 409
    eu = query('SELECT id FROM users WHERE email=?', (email,), one=True)
    if eu: return jsonify({'error':'Email already registered'}), 409

    uid = execute('INSERT INTO users (email,password_hash,role) VALUES (?,?,?)',
                  (email, generate_password_hash(password), 'student'))
    execute('INSERT INTO students (usn,user_id,full_name,section_id,email,phone,proctor_id,batch) VALUES (?,?,?,?,?,?,?,?)',
            (usn, uid, name, section, email, phone, proctor or None, batch))

    # Auto-enroll in section's core courses
    courses = query('SELECT course_code FROM course_allocations WHERE section_id=?', (section,))
    for c in courses:
        try:
            execute('INSERT OR IGNORE INTO enrollments (usn,section_id,course_code) VALUES (?,?,?)',
                    (usn, section, c['course_code']))
        except:
            pass
    return jsonify({'success': True, 'usn': usn})

@app.route('/api/admin/students/<usn>', methods=['PUT'])
@role_required('admin')
def admin_update_student(usn):
    data = request.get_json() or {}
    s = query('SELECT user_id FROM students WHERE usn=?', (usn,), one=True)
    if not s: return jsonify({'error':'Student not found'}), 404
    if 'account_status' in data:
        execute('UPDATE students SET account_status=? WHERE usn=?', (data['account_status'], usn))
        is_active = 1 if data['account_status'] == 'Active' else 0
        execute('UPDATE users SET is_active=? WHERE id=?', (is_active, s['user_id']))
    for field in ['full_name','section_id','phone','proctor_id','batch']:
        if field in data:
            execute(f'UPDATE students SET {field}=? WHERE usn=?', (data[field], usn))
    return jsonify({'success': True})

@app.route('/api/admin/students/<usn>', methods=['DELETE'])
@role_required('admin')
def admin_delete_student(usn):
    s = query('SELECT user_id FROM students WHERE usn=?', (usn,), one=True)
    if not s: return jsonify({'error':'Not found'}), 404
    execute('UPDATE students SET account_status="Inactive" WHERE usn=?', (usn,))
    execute('UPDATE users SET is_active=0 WHERE id=?', (s['user_id'],))
    return jsonify({'success': True})

# -- Teacher Management
@app.route('/api/admin/teachers', methods=['GET'])
@role_required('admin')
def admin_list_teachers():
    rows = query('SELECT * FROM teachers ORDER BY teacher_id')
    return jsonify(rows2list(rows))

@app.route('/api/admin/teachers', methods=['POST'])
@role_required('admin')
def admin_add_teacher():
    data = request.get_json() or {}
    tid   = (data.get('teacher_id') or '').strip().upper()
    name  = (data.get('full_name') or '').strip()
    email = (data.get('email') or '').strip().lower()
    desig = data.get('designation','')
    dept  = data.get('department','CSE')
    phone = data.get('phone','')
    pw    = data.get('password','Teacher@123')
    if not all([tid, name, email]): return jsonify({'error':'ID, name and email required'}), 400
    eu = query('SELECT id FROM users WHERE email=?', (email,), one=True)
    if eu: return jsonify({'error':'Email already registered'}), 409
    uid = execute('INSERT INTO users (email,password_hash,role) VALUES (?,?,?)',
                  (email, generate_password_hash(pw), 'teacher'))
    execute('INSERT INTO teachers (teacher_id,user_id,full_name,designation,department,email,phone) VALUES (?,?,?,?,?,?,?)',
            (tid, uid, name, desig, dept, email, phone))
    return jsonify({'success': True})

@app.route('/api/admin/teachers/<tid>', methods=['PUT'])
@role_required('admin')
def admin_update_teacher(tid):
    data = request.get_json() or {}
    for field in ['full_name','designation','department','phone']:
        if field in data:
            execute(f'UPDATE teachers SET {field}=? WHERE teacher_id=?', (data[field], tid))
    if 'is_active' in data:
        execute('UPDATE teachers SET is_active=? WHERE teacher_id=?', (data['is_active'], tid))
        t = query('SELECT user_id FROM teachers WHERE teacher_id=?', (tid,), one=True)
        if t: execute('UPDATE users SET is_active=? WHERE id=?', (data['is_active'], t['user_id']))
    return jsonify({'success': True})

# -- Allocations
@app.route('/api/admin/allocations', methods=['GET'])
@role_required('admin')
def admin_allocations():
    rows = query('''SELECT ca.*, c.course_title, t.full_name as teacher_name, s.section_name
                    FROM course_allocations ca
                    JOIN courses c ON c.course_code=ca.course_code
                    JOIN teachers t ON t.teacher_id=ca.teacher_id
                    JOIN sections s ON s.section_id=ca.section_id
                    ORDER BY ca.section_id, ca.course_code''')
    return jsonify(rows2list(rows))

@app.route('/api/admin/allocations', methods=['POST'])
@role_required('admin')
def admin_add_allocation():
    data = request.get_json() or {}
    execute('INSERT OR REPLACE INTO course_allocations (section_id,course_code,teacher_id) VALUES (?,?,?)',
            (data['section_id'], data['course_code'], data['teacher_id']))
    return jsonify({'success': True})

# -- Events / Calendar
@app.route('/api/events', methods=['GET'])
@login_required
def get_events():
    rows = query('''SELECT * FROM academic_events ORDER BY event_date''')
    return jsonify(rows2list(rows))

@app.route('/api/events', methods=['POST'])
@role_required('admin')
def add_event():
    data = request.get_json() or {}
    title = (data.get('title') or '').strip()
    if not title: return jsonify({'error':'Title required'}), 400
    execute('''INSERT INTO academic_events (title,event_date,end_date,event_type,description,is_holiday,target_semester,created_by)
               VALUES (?,?,?,?,?,?,?,?)''',
            (title, data.get('event_date'), data.get('end_date'), data.get('event_type','other'),
             data.get('description',''), 1 if data.get('is_holiday') else 0,
             data.get('target_semester'), session.get('email','')))
    return jsonify({'success': True})

@app.route('/api/events/<int:eid>', methods=['PUT'])
@role_required('admin')
def update_event(eid):
    data = request.get_json() or {}
    for f in ['title','event_date','end_date','event_type','description','is_holiday']:
        if f in data:
            execute(f'UPDATE academic_events SET {f}=? WHERE event_id=?', (data[f], eid))
    return jsonify({'success': True})

@app.route('/api/events/<int:eid>', methods=['DELETE'])
@role_required('admin')
def delete_event(eid):
    execute('DELETE FROM academic_events WHERE event_id=?', (eid,))
    return jsonify({'success': True})

# -- Announcements
@app.route('/api/announcements', methods=['GET'])
@login_required
def get_announcements():
    role = session.get('role','')
    if role == 'admin':
        rows = query('SELECT * FROM announcements WHERE is_active=1 ORDER BY posted_at DESC')
    elif role == 'teacher':
        rows = query('''SELECT * FROM announcements WHERE is_active=1 AND audience IN ("all","teachers")
                        ORDER BY posted_at DESC''')
    else:
        rows = query('''SELECT * FROM announcements WHERE is_active=1 AND audience IN ("all","students","section")
                        ORDER BY posted_at DESC''')
    return jsonify(rows2list(rows))

@app.route('/api/announcements', methods=['POST'])
@role_required('admin')
def admin_post_announcement():
    data = request.get_json() or {}
    a = get_admin(session['user_id'])
    title = (data.get('title') or '').strip()
    if not title: return jsonify({'error':'Title required'}), 400
    execute('''INSERT INTO announcements (title,body,audience,target_section,target_course,posted_by,posted_by_role,is_pinned)
               VALUES (?,?,?,?,?,?,?,?)''',
            (title, data.get('body',''), data.get('audience','all'),
             data.get('target_section',''), data.get('target_course',''),
             a['full_name'] if a else 'Admin', 'admin',
             1 if data.get('is_pinned') else 0))
    return jsonify({'success': True})

@app.route('/api/announcements/<int:aid>', methods=['DELETE'])
@role_required('admin')
def delete_announcement(aid):
    execute('UPDATE announcements SET is_active=0 WHERE announcement_id=?', (aid,))
    return jsonify({'success': True})

# -- Courses / Sections
@app.route('/api/courses', methods=['GET'])
@login_required
def get_courses():
    rows = query('SELECT * FROM courses ORDER BY course_code')
    return jsonify(rows2list(rows))

@app.route('/api/sections', methods=['GET'])
@login_required
def get_sections():
    rows = query('SELECT * FROM sections ORDER BY section_id')
    return jsonify(rows2list(rows))

@app.route('/api/admin/courses', methods=['POST'])
@role_required('admin')
def admin_add_course():
    data = request.get_json() or {}
    execute('''INSERT INTO courses (course_code,course_title,category,ltp,credits,hours_per_week,is_elective)
               VALUES (?,?,?,?,?,?,?)''',
            (data.get('course_code'), data.get('course_title'), data.get('category',''),
             data.get('ltp',''), data.get('credits',0), data.get('hours_per_week',0),
             1 if data.get('is_elective') else 0))
    return jsonify({'success': True})

@app.route('/api/admin/departments', methods=['GET'])
@role_required('admin')
def admin_get_departments():
    rows = query('SELECT * FROM departments ORDER BY id')
    return jsonify(rows2list(rows))

@app.route('/api/admin/departments/<dept_id>/toggle', methods=['POST'])
@role_required('admin')
def admin_toggle_department(dept_id):
    d = query('SELECT is_active FROM departments WHERE id=?', (dept_id,), one=True)
    if not d:
        return jsonify({'error': 'Department not found'}), 404
    new_val = 0 if d['is_active'] else 1
    execute('UPDATE departments SET is_active=? WHERE id=?', (new_val, dept_id))
    return jsonify({'success': True, 'is_active': new_val})

# -- Timetable
@app.route('/api/timetable', methods=['GET'])
@login_required
def get_timetable():
    section_id = request.args.get('section_id','')
    if section_id:
        rows = query('''SELECT tt.*, c.course_title, t.full_name as teacher_name
                        FROM timetable tt
                        LEFT JOIN courses c ON c.course_code=tt.course_code
                        LEFT JOIN teachers t ON t.teacher_id=tt.teacher_id
                        WHERE tt.section_id=?
                        ORDER BY CASE day_of_week WHEN "Monday" THEN 1 WHEN "Tuesday" THEN 2 WHEN "Wednesday" THEN 3
                        WHEN "Thursday" THEN 4 WHEN "Friday" THEN 5 WHEN "Saturday" THEN 6 ELSE 7 END, tt.start_time''',
                     (section_id,))
    else:
        rows = query('''SELECT tt.*, c.course_title, t.full_name as teacher_name
                        FROM timetable tt
                        LEFT JOIN courses c ON c.course_code=tt.course_code
                        LEFT JOIN teachers t ON t.teacher_id=tt.teacher_id
                        ORDER BY tt.section_id''')
    return jsonify(rows2list(rows))

@app.route('/api/admin/timetable', methods=['POST'])
@role_required('admin')
def admin_add_timetable_slot():
    data = request.get_json() or {}
    execute('''INSERT INTO timetable (section_id,day_of_week,start_time,end_time,course_code,teacher_id,room,slot_type)
               VALUES (?,?,?,?,?,?,?,?)''',
            (data['section_id'], data['day_of_week'], data['start_time'], data['end_time'],
             data.get('course_code'), data.get('teacher_id'), data.get('room',''), data.get('slot_type','lecture')))
    return jsonify({'success': True})

@app.route('/api/admin/timetable/<int:tid>', methods=['DELETE'])
@role_required('admin')
def admin_delete_timetable_slot(tid):
    execute('DELETE FROM timetable WHERE timetable_id=?', (tid,))
    return jsonify({'success': True})

# -- Resources
@app.route('/api/resources', methods=['GET'])
@login_required
def get_resources():
    course_code = request.args.get('course_code','')
    if course_code:
        rows = query('SELECT * FROM resources WHERE course_code=? AND is_visible=1 ORDER BY resource_type,unit_number', (course_code,))
    else:
        rows = query('SELECT * FROM resources WHERE is_visible=1 ORDER BY course_code,resource_type,unit_number')
    return jsonify(rows2list(rows))

@app.route('/api/resources/file/<filename>')
@login_required
def serve_resource(filename):
    safe_name = os.path.basename(filename)
    full_path = os.path.join(NOTES_FOLDER, safe_name)
    if not os.path.isfile(full_path):
        return (
            f"<html><body style='font-family:sans-serif;padding:40px;max-width:600px;margin:auto'>"
            f"<h2>Study Material Not Placed Locally Yet</h2>"
            f"<p>The resource <code>{safe_name}</code> is registered in BMSConnect, "
            f"but the physical file has not been placed in the local notes folder yet.</p>"
            f"<p>Place the file at:<br><code>bmsconnect/resources/notes/{safe_name}</code></p>"
            f"</body></html>",
            404,
            {'Content-Type': 'text/html; charset=utf-8'}
        )
    return send_from_directory(NOTES_FOLDER, safe_name)

@app.route('/api/uploads/file/<filename>')
@login_required
def serve_upload(filename):
    return send_from_directory(UPLOAD_FOLDER, filename)

# -- Admin timetable teacher view
@app.route('/api/teacher/timetable', methods=['GET'])
@role_required('teacher')
def teacher_timetable():
    t = get_teacher(session['user_id'])
    if not t: return jsonify([])
    rows = query('''SELECT tt.*, s.section_name, c.course_title
                    FROM timetable tt
                    JOIN sections s ON s.section_id=tt.section_id
                    LEFT JOIN courses c ON c.course_code=tt.course_code
                    WHERE tt.teacher_id=?
                    ORDER BY CASE day_of_week WHEN "Monday" THEN 1 WHEN "Tuesday" THEN 2 WHEN "Wednesday" THEN 3
                    WHEN "Thursday" THEN 4 WHEN "Friday" THEN 5 WHEN "Saturday" THEN 6 ELSE 7 END, tt.start_time''',
                 (t['teacher_id'],))
    return jsonify(rows2list(rows))

# ──────────────────────────────────────────────
# File server for static assets
# ──────────────────────────────────────────────
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/healthz')
def healthz():
    """Render health-check endpoint."""
    return jsonify({'status': 'ok', 'app': 'BMSConnect'}), 200

@app.route('/<path:path>')
def catch_all(path):
    return render_template('index.html')

# ──────────────────────────────────────────────
# Start
# ──────────────────────────────────────────────
if __name__ == '__main__':
    # Import and run seed on first start
    from seed import init_db
    init_db()
    debug = os.environ.get('FLASK_DEBUG', 'true').lower() == 'true'
    port  = int(os.environ.get('PORT', 5000))
    host  = '0.0.0.0' if IS_PROD else '127.0.0.1'
    print(f"\n✅ BMSConnect running at http://{host}:{port}\n")
    app.run(debug=debug, host=host, port=port)
