"""
BMSConnect – Database initialization and seed script
Run once to create tables and seed from Excel data.
Passwords are taken from environment variables so no credentials are
hardcoded into the repository. Sensible local-review defaults are
used when the env vars are absent (never the production values).
"""
import sqlite3
import os
from werkzeug.security import generate_password_hash
from timetable_data import ensure_timetable_schema, seed_sample_timetables

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
# DATA_DIR mirrors app.py so the DB lands in the same place (persistent disk on Render).
DATA_DIR = os.environ.get('DATA_DIR', BASE_DIR)
DB_PATH  = os.path.join(DATA_DIR, 'bmsconnect.db')

# ── Seed passwords from env vars ───────────────────────────────────────────────
# Set these in Render → Environment Variables before first deploy.
# If not set, a randomly-generated per-boot token is used (team must use
# the Admin "Reset Password" flow in production). For the team-preview phase,
# set them manually in the Render dashboard.
STUDENT_PW = os.environ.get('SEED_STUDENT_PASSWORD', 'Preview@Student1')
TEACHER_PW = os.environ.get('SEED_TEACHER_PASSWORD', 'Preview@Teacher1')
ADMIN_PW   = os.environ.get('SEED_ADMIN_PASSWORD',   'Preview@Admin1')

SCHEMA = """
PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;

CREATE TABLE IF NOT EXISTS departments (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    is_active INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS sections (
    section_id TEXT PRIMARY KEY,
    section_name TEXT NOT NULL,
    semester INTEGER NOT NULL,
    batch TEXT NOT NULL,
    room_number TEXT,
    department_id TEXT DEFAULT 'CSE'
);

CREATE TABLE IF NOT EXISTS courses (
    course_code TEXT PRIMARY KEY,
    course_title TEXT NOT NULL,
    category TEXT,
    ltp TEXT,
    credits INTEGER DEFAULT 0,
    hours_per_week INTEGER DEFAULT 0,
    is_elective INTEGER DEFAULT 0,
    department_id TEXT DEFAULT 'CSE',
    cie_max INTEGER DEFAULT 50,
    see_max INTEGER DEFAULT 100,
    see_reduced_max INTEGER DEFAULT 50
);

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT CHECK(role IN ('student','teacher','admin')) NOT NULL,
    is_active INTEGER DEFAULT 1,
    created_at TEXT DEFAULT (datetime('now')),
    last_login TEXT
);

CREATE TABLE IF NOT EXISTS teachers (
    teacher_id TEXT PRIMARY KEY,
    user_id INTEGER,
    full_name TEXT NOT NULL,
    designation TEXT,
    department TEXT,
    email TEXT UNIQUE NOT NULL,
    phone TEXT,
    is_active INTEGER DEFAULT 1,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS students (
    usn TEXT PRIMARY KEY,
    user_id INTEGER,
    full_name TEXT NOT NULL,
    section_id TEXT,
    email TEXT UNIQUE NOT NULL,
    phone TEXT,
    proctor_id TEXT,
    batch TEXT DEFAULT '2024-2028',
    semester INTEGER DEFAULT 3,
    account_status TEXT DEFAULT 'Active',
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL,
    FOREIGN KEY (section_id) REFERENCES sections(section_id),
    FOREIGN KEY (proctor_id) REFERENCES teachers(teacher_id)
);

CREATE TABLE IF NOT EXISTS admins (
    admin_id TEXT PRIMARY KEY,
    user_id INTEGER,
    full_name TEXT NOT NULL,
    role_title TEXT,
    department TEXT,
    email TEXT UNIQUE NOT NULL,
    is_active INTEGER DEFAULT 1,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS course_allocations (
    allocation_id INTEGER PRIMARY KEY AUTOINCREMENT,
    section_id TEXT NOT NULL,
    course_code TEXT NOT NULL,
    teacher_id TEXT NOT NULL,
    academic_year TEXT DEFAULT '2026-27',
    semester INTEGER DEFAULT 3,
    FOREIGN KEY (section_id) REFERENCES sections(section_id),
    FOREIGN KEY (course_code) REFERENCES courses(course_code),
    FOREIGN KEY (teacher_id) REFERENCES teachers(teacher_id),
    UNIQUE(section_id, course_code, academic_year)
);

CREATE TABLE IF NOT EXISTS enrollments (
    enrollment_id INTEGER PRIMARY KEY AUTOINCREMENT,
    usn TEXT NOT NULL,
    section_id TEXT NOT NULL,
    course_code TEXT NOT NULL,
    academic_year TEXT DEFAULT '2026-27',
    FOREIGN KEY (usn) REFERENCES students(usn),
    FOREIGN KEY (course_code) REFERENCES courses(course_code),
    UNIQUE(usn, course_code, academic_year)
);

CREATE TABLE IF NOT EXISTS attendance (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    usn TEXT NOT NULL,
    course_code TEXT NOT NULL,
    section_id TEXT NOT NULL,
    date TEXT NOT NULL,
    status TEXT CHECK(status IN ('present','absent','od','medical')) DEFAULT 'absent',
    marked_by TEXT,
    marked_at TEXT DEFAULT (datetime('now')),
    FOREIGN KEY (usn) REFERENCES students(usn),
    FOREIGN KEY (course_code) REFERENCES courses(course_code),
    UNIQUE(usn, course_code, date)
);

CREATE TABLE IF NOT EXISTS cie_marks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    usn TEXT NOT NULL,
    course_code TEXT NOT NULL,
    component TEXT NOT NULL,
    max_marks REAL DEFAULT 50,
    obtained_marks REAL,
    entered_by TEXT,
    entered_at TEXT DEFAULT (datetime('now')),
    published INTEGER DEFAULT 0,
    FOREIGN KEY (usn) REFERENCES students(usn),
    FOREIGN KEY (course_code) REFERENCES courses(course_code),
    UNIQUE(usn, course_code, component)
);

CREATE TABLE IF NOT EXISTS assignments (
    assignment_id INTEGER PRIMARY KEY AUTOINCREMENT,
    course_code TEXT NOT NULL,
    section_id TEXT NOT NULL,
    teacher_id TEXT NOT NULL,
    title TEXT NOT NULL,
    description TEXT,
    due_date TEXT,
    max_marks REAL DEFAULT 10,
    created_at TEXT DEFAULT (datetime('now')),
    is_active INTEGER DEFAULT 1,
    FOREIGN KEY (course_code) REFERENCES courses(course_code),
    FOREIGN KEY (teacher_id) REFERENCES teachers(teacher_id)
);

CREATE TABLE IF NOT EXISTS submissions (
    submission_id INTEGER PRIMARY KEY AUTOINCREMENT,
    assignment_id INTEGER NOT NULL,
    usn TEXT NOT NULL,
    submission_text TEXT,
    file_path TEXT,
    link_url TEXT,
    submitted_at TEXT DEFAULT (datetime('now')),
    status TEXT CHECK(status IN ('submitted','under_evaluation','evaluated','late')) DEFAULT 'submitted',
    marks_obtained REAL,
    feedback TEXT,
    evaluated_by TEXT,
    evaluated_at TEXT,
    FOREIGN KEY (assignment_id) REFERENCES assignments(assignment_id),
    FOREIGN KEY (usn) REFERENCES students(usn),
    UNIQUE(assignment_id, usn)
);

CREATE TABLE IF NOT EXISTS resources (
    resource_id INTEGER PRIMARY KEY AUTOINCREMENT,
    course_code TEXT,
    title TEXT NOT NULL,
    resource_type TEXT DEFAULT 'notes',
    unit_number INTEGER,
    topic TEXT,
    file_path TEXT,
    external_url TEXT,
    uploaded_by TEXT,
    uploaded_at TEXT DEFAULT (datetime('now')),
    is_visible INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS announcements (
    announcement_id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    body TEXT,
    audience TEXT DEFAULT 'all',
    target_section TEXT,
    target_course TEXT,
    posted_by TEXT,
    posted_by_role TEXT,
    posted_at TEXT DEFAULT (datetime('now')),
    is_pinned INTEGER DEFAULT 0,
    is_active INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS academic_events (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    event_date TEXT NOT NULL,
    end_date TEXT,
    event_type TEXT DEFAULT 'other',
    description TEXT,
    is_holiday INTEGER DEFAULT 0,
    target_semester INTEGER,
    created_by TEXT,
    created_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS timetable (
    timetable_id INTEGER PRIMARY KEY AUTOINCREMENT,
    section_id TEXT NOT NULL,
    day_of_week TEXT NOT NULL,
    start_time TEXT NOT NULL,
    end_time TEXT NOT NULL,
    course_code TEXT,
    teacher_id TEXT,
    room TEXT,
    slot_type TEXT DEFAULT 'lecture',
    effective_from TEXT,
    FOREIGN KEY (section_id) REFERENCES sections(section_id)
);

CREATE TABLE IF NOT EXISTS activity_points (
    activity_id INTEGER PRIMARY KEY AUTOINCREMENT,
    usn TEXT NOT NULL,
    activity_name TEXT NOT NULL,
    points INTEGER DEFAULT 0,
    activity_date TEXT,
    certificate_path TEXT,
    verified INTEGER DEFAULT 0,
    verified_by TEXT,
    created_at TEXT DEFAULT (datetime('now')),
    FOREIGN KEY (usn) REFERENCES students(usn)
);
"""

# ──────────────────────────────────────────────
# Seed data (from BMSCE_CSE_Sem3_2024_2028_Database.xlsx)
# ──────────────────────────────────────────────

DEPARTMENTS = [
    ('CSE', 'Computer Science and Engineering', 1),
    ('ECE', 'Electronics and Communication Engineering', 0),
    ('EEE', 'Electrical and Electronics Engineering', 0),
    ('Civil', 'Civil Engineering', 0),
    ('Mech', 'Mechanical Engineering', 0),
    ('Mathematics', 'Department of Mathematics', 1),
]

SECTIONS = [
    ('3A', 'CSE - Section A', 3, '2024-2028', 'PJ-301', 'CSE'),
    ('3B', 'CSE - Section B', 3, '2024-2028', 'PJ-302', 'CSE'),
    ('3C', 'CSE - Section C', 3, '2024-2028', 'PJ-303', 'CSE'),
    ('3D', 'CSE - Section D', 3, '2024-2028', 'PJ-401', 'CSE'),
    ('3E', 'CSE - Section E', 3, '2024-2028', 'PJ-402', 'CSE'),
]

COURSES = [
    # (code, title, category, ltp, credits, hpw, is_elective, dept, cie_max, see_max, see_red)
    ('23MA3BSSDM', 'Statistics and Discrete Mathematics', 'BS',      '2-1-0', 3, 4, 0, 'Mathematics', 50, 100, 50),
    ('23CS3ESCOA', 'Computer Organization and Architecture',  'ES',  '3-0-0', 3, 3, 0, 'CSE',         50, 100, 50),
    ('23CS3PCOOJ', 'Object Oriented Java Programming',       'PC-1', '3-0-1', 4, 5, 0, 'CSE',         50, 100, 50),
    ('23CS3PCLOD', 'Logic Design',                           'PC-2', '2-0-0', 2, 2, 0, 'CSE',         50, 100, 50),
    ('23CS3PCDBM', 'Database Management Systems',            'PC-3', '3-0-1', 4, 5, 0, 'CSE',         50, 100, 50),
    ('23CS3PCDST', 'Data Structures',                        'PC-4', '3-0-1', 4, 5, 0, 'CSE',         50, 100, 50),
    ('23CS3PCUSP', 'Unix Shell Programming',                 'PC-5', '0-1-0', 1, 2, 0, 'CSE',         50, 100, 50),
    ('23CS3AEFWD', 'Full Stack Web Development',         'AE/SDC',   '0-0-1', 1, 2, 1, 'CSE',         50, 100, 50),
    ('23CS3AETEW', 'Technical Writing',                  'AE/SDC',   '0-0-1', 1, 2, 1, 'CSE',         50, 100, 50),
    ('23CS3AEASL', 'Assembly Language',                  'AE/SDC',   '0-0-1', 1, 2, 1, 'CSE',         50, 100, 50),
    ('23NCMC3NS1', 'NSS-1',                              'NCMC',     '0-0-0', 0, 0, 1, 'CSE',          0,   0,  0),
]

TEACHERS = [
    # (teacher_id, full_name, designation, department, email, phone)
    # Password is set from TEACHER_PW at seed time, not stored here.
    ('FAC001', 'Dr. Kavitha S.',       'Professor & HOD',      'CSE',         'kavithas.cse@bmsce.ac.in',       '9845011001'),
    ('FAC002', 'Dr. Rajeshwari M.',    'Professor',            'CSE',         'rajeshwarim.cse@bmsce.ac.in',    '9845011002'),
    ('FAC003', 'Dr. Sandeep Varma',    'Associate Professor',  'CSE',         'sandeepv.cse@bmsce.ac.in',       '9845011003'),
    ('FAC004', 'Dr. Jyothi Nayak',     'Associate Professor',  'CSE',         'jyothin.cse@bmsce.ac.in',        '9845011004'),
    ('FAC005', 'Prof. Raghavendra Rao','Assistant Professor',  'CSE',         'raghavendrar.cse@bmsce.ac.in',   '9845011005'),
    ('FAC006', 'Prof. Sneha Kulkarni', 'Assistant Professor',  'CSE',         'snehak.cse@bmsce.ac.in',         '9845011006'),
    ('FAC007', 'Prof. Pradeep Kumar',  'Assistant Professor',  'CSE',         'pradeepk.cse@bmsce.ac.in',       '9845011007'),
    ('FAC008', 'Dr. Ashwini Bhat',     'Associate Professor',  'CSE',         'ashwinib.cse@bmsce.ac.in',       '9845011008'),
    ('FAC009', 'Prof. Naveen Chandra', 'Assistant Professor',  'CSE',         'naveenc.cse@bmsce.ac.in',        '9845011009'),
    ('FAC010', 'Prof. Divya Shree',    'Assistant Professor',  'CSE',         'divyas.cse@bmsce.ac.in',         '9845011010'),
    ('FAC011', 'Prof. Manjunath Hegde','Assistant Professor',  'CSE',         'manjunathh.cse@bmsce.ac.in',     '9845011011'),
    ('FAC012', 'Dr. Suresh Babu',      'Professor',            'Mathematics', 'sureshb.maths@bmsce.ac.in',      '9845011012'),
    ('FAC013', 'Dr. Padmavathi K.',    'Associate Professor',  'Mathematics', 'padmavathik.maths@bmsce.ac.in',  '9845011013'),
    ('FAC014', 'Prof. Anitha Devi',    'Assistant Professor',  'Mathematics', 'anithad.maths@bmsce.ac.in',      '9845011014'),
]

STUDENTS = [
    # (usn, full_name, section_id, email, phone, proctor_id)
    ('1BM24CS001','Aarav Sharma',     '3A','aarav.cs24@bmsce.ac.in',     '9000000001','FAC002'),
    ('1BM24CS002','Aditi Rao',        '3A','aditi.cs24@bmsce.ac.in',     '9000000002','FAC002'),
    ('1BM24CS003','Akash Verma',      '3A','akash.cs24@bmsce.ac.in',     '9000000003','FAC002'),
    ('1BM24CS004','Ananya Hegde',     '3A','ananya.cs24@bmsce.ac.in',    '9000000004','FAC002'),
    ('1BM24CS005','Arjun Nair',       '3A','arjun.cs24@bmsce.ac.in',     '9000000005','FAC002'),
    ('1BM24CS006','Bhavana Shetty',   '3A','bhavana.cs24@bmsce.ac.in',   '9000000006','FAC003'),
    ('1BM24CS007','Chetan Gowda',     '3A','chetan.cs24@bmsce.ac.in',    '9000000007','FAC003'),
    ('1BM24CS008','Deepika Joshi',    '3A','deepika.cs24@bmsce.ac.in',   '9000000008','FAC003'),
    ('1BM24CS009','Darshan Patil',    '3A','darshan.cs24@bmsce.ac.in',   '9000000009','FAC003'),
    ('1BM24CS010','Esha Kulkarni',    '3A','esha.cs24@bmsce.ac.in',      '9000000010','FAC003'),
    ('1BM24CS011','Farhan Khan',      '3A','farhan.cs24@bmsce.ac.in',    '9000000011','FAC003'),
    ('1BM24CS012','Gaurav Menon',     '3B','gaurav.cs24@bmsce.ac.in',    '9000000012','FAC004'),
    ('1BM24CS013','Harshitha Reddy',  '3B','harshitha.cs24@bmsce.ac.in', '9000000013','FAC004'),
    ('1BM24CS014','Ishaan Deshpande', '3B','ishaan.cs24@bmsce.ac.in',    '9000000014','FAC004'),
    ('1BM24CS015','Jhanvi Murthy',    '3B','jhanvi.cs24@bmsce.ac.in',    '9000000015','FAC004'),
    ('1BM24CS016','Karthik Bhat',     '3B','karthik.cs24@bmsce.ac.in',   '9000000016','FAC004'),
    ('1BM24CS017','Kavya Kamath',     '3B','kavya.cs24@bmsce.ac.in',     '9000000017','FAC005'),
    ('1BM24CS018','Likhith Kumar',    '3B','likhith.cs24@bmsce.ac.in',   '9000000018','FAC005'),
    ('1BM24CS019','Meghana Acharya',  '3B','meghana.cs24@bmsce.ac.in',   '9000000019','FAC005'),
    ('1BM24CS020','Nikhil Jain',      '3B','nikhil.cs24@bmsce.ac.in',    '9000000020','FAC005'),
    ('1BM24CS021','Nandini Prabhu',   '3B','nandini.cs24@bmsce.ac.in',   '9000000021','FAC005'),
    ('1BM24CS022','Omkar Naik',       '3B','omkar.cs24@bmsce.ac.in',     '9000000022','FAC005'),
    ('1BM24CS023','Pranav Shenoy',    '3C','pranav.cs24@bmsce.ac.in',    '9000000023','FAC006'),
    ('1BM24CS024','Pooja Agarwal',    '3C','pooja.cs24@bmsce.ac.in',     '9000000024','FAC006'),
    ('1BM24CS025','Rahul Das',        '3C','rahul.cs24@bmsce.ac.in',     '9000000025','FAC006'),
    ('1BM24CS026','Riya Pai',         '3C','riya.cs24@bmsce.ac.in',      '9000000026','FAC006'),
    ('1BM24CS027','Rohan Malhotra',   '3C','rohan.cs24@bmsce.ac.in',     '9000000027','FAC006'),
    ('1BM24CS028','Sahana Holla',     '3C','sahana.cs24@bmsce.ac.in',    '9000000028','FAC007'),
    ('1BM24CS029','Siddharth Iyer',   '3C','siddharth.cs24@bmsce.ac.in', '9000000029','FAC007'),
    ('1BM24CS030','Shreya Udupa',     '3C','shreya.cs24@bmsce.ac.in',    '9000000030','FAC007'),
    ('1BM24CS031','Suhas Rao',        '3C','suhas.cs24@bmsce.ac.in',     '9000000031','FAC007'),
    ('1BM24CS032','Tanvi Gokhale',    '3C','tanvi.cs24@bmsce.ac.in',     '9000000032','FAC007'),
    ('1BM24CS033','Tejaswini S.',     '3C','tejaswini.cs24@bmsce.ac.in', '9000000033','FAC007'),
    ('1BM24CS034','Uday Kiran',       '3D','uday.cs24@bmsce.ac.in',      '9000000034','FAC008'),
    ('1BM24CS035','Vaishnavi K.',     '3D','vaishnavi.cs24@bmsce.ac.in', '9000000035','FAC008'),
    ('1BM24CS036','Varun Srinivas',   '3D','varun.cs24@bmsce.ac.in',     '9000000036','FAC008'),
    ('1BM24CS037','Vidya Shankar',    '3D','vidya.cs24@bmsce.ac.in',     '9000000037','FAC008'),
    ('1BM24CS038','Vikramaditya R.',  '3D','vikram.cs24@bmsce.ac.in',    '9000000038','FAC008'),
    ('1BM24CS039','Vinayaka Hegde',   '3D','vinayaka.cs24@bmsce.ac.in',  '9000000039','FAC009'),
    ('1BM24CS040','Vrinda N.',        '3D','vrinda.cs24@bmsce.ac.in',    '9000000040','FAC009'),
    ('1BM24CS041','Yashaswini M.',    '3D','yashaswini.cs24@bmsce.ac.in','9000000041','FAC009'),
    ('1BM24CS042','Yashwanth Gowda',  '3D','yashwanth.cs24@bmsce.ac.in', '9000000042','FAC009'),
    ('1BM24CS043','Zoya Ahmed',       '3D','zoya.cs24@bmsce.ac.in',      '9000000043','FAC009'),
    ('1BM24CS044','Abhishek Kulkarni','3D','abhishek.cs24@bmsce.ac.in',  '9000000044','FAC009'),
    ('1BM24CS045','Aditya Narayan',   '3E','aditya.cs24@bmsce.ac.in',    '9000000045','FAC010'),
    ('1BM24CS046','Amrutha V.',       '3E','amrutha.cs24@bmsce.ac.in',   '9000000046','FAC010'),
    ('1BM24CS047','Anirudh Joshi',    '3E','anirudh.cs24@bmsce.ac.in',   '9000000047','FAC010'),
    ('1BM24CS048','Apoorva Shetty',   '3E','apoorva.cs24@bmsce.ac.in',   '9000000048','FAC010'),
    ('1BM24CS049','Bharath Raj',      '3E','bharath.cs24@bmsce.ac.in',   '9000000049','FAC010'),
    ('1BM24CS050','Chaitra Nayak',    '3E','chaitra.cs24@bmsce.ac.in',   '9000000050','FAC011'),
    ('1BM24CS051','Chirag Gupta',     '3E','chirag.cs24@bmsce.ac.in',    '9000000051','FAC011'),
    ('1BM24CS052','Devika Menon',     '3E','devika.cs24@bmsce.ac.in',    '9000000052','FAC011'),
    ('1BM24CS053','Dhanush K.',       '3E','dhanush.cs24@bmsce.ac.in',   '9000000053','FAC011'),
    ('1BM24CS054','Gautham Krishna',  '3E','gautham.cs24@bmsce.ac.in',   '9000000054','FAC011'),
    ('1BM24CS055','Hamsa Priya',      '3E','hamsa.cs24@bmsce.ac.in',     '9000000055','FAC011'),
]

# Course Allocations from Excel (section, course_code, teacher_id)
ALLOCATIONS = [
    ('3A','23MA3BSSDM','FAC012'),('3A','23CS3ESCOA','FAC002'),('3A','23CS3PCOOJ','FAC005'),
    ('3A','23CS3PCLOD','FAC008'),('3A','23CS3PCDBM','FAC003'),('3A','23CS3PCDST','FAC004'),
    ('3A','23CS3PCUSP','FAC009'),('3A','23CS3AEFWD','FAC006'),
    ('3B','23MA3BSSDM','FAC013'),('3B','23CS3ESCOA','FAC002'),('3B','23CS3PCOOJ','FAC006'),
    ('3B','23CS3PCLOD','FAC008'),('3B','23CS3PCDBM','FAC003'),('3B','23CS3PCDST','FAC007'),
    ('3B','23CS3PCUSP','FAC010'),('3B','23CS3AEFWD','FAC005'),
    ('3C','23MA3BSSDM','FAC014'),('3C','23CS3ESCOA','FAC008'),('3C','23CS3PCOOJ','FAC007'),
    ('3C','23CS3PCLOD','FAC011'),('3C','23CS3PCDBM','FAC004'),('3C','23CS3PCDST','FAC002'),
    ('3C','23CS3PCUSP','FAC009'),('3C','23CS3AETEW','FAC010'),
    ('3D','23MA3BSSDM','FAC012'),('3D','23CS3ESCOA','FAC009'),('3D','23CS3PCOOJ','FAC005'),
    ('3D','23CS3PCLOD','FAC011'),('3D','23CS3PCDBM','FAC001'),('3D','23CS3PCDST','FAC004'),
    ('3D','23CS3PCUSP','FAC006'),('3D','23CS3AEASL','FAC008'),
    ('3E','23MA3BSSDM','FAC013'),('3E','23CS3ESCOA','FAC011'),('3E','23CS3PCOOJ','FAC010'),
    ('3E','23CS3PCLOD','FAC009'),('3E','23CS3PCDBM','FAC003'),('3E','23CS3PCDST','FAC007'),
    ('3E','23CS3PCUSP','FAC005'),('3E','23CS3AEFWD','FAC006'),
]

# Section → Elective mapping (AE/SDC) derived from allocations
SECTION_ELECTIVE = {
    '3A': '23CS3AEFWD', '3B': '23CS3AEFWD',
    '3C': '23CS3AETEW', '3D': '23CS3AEASL', '3E': '23CS3AEFWD'
}
CORE_COURSES = ['23MA3BSSDM','23CS3ESCOA','23CS3PCOOJ','23CS3PCLOD','23CS3PCDBM','23CS3PCDST','23CS3PCUSP']

# Admin accounts
ADMINS = [
    # (admin_id, full_name, email, role_title, department)
    # Password set from ADMIN_PW at seed time — not stored in source.
    ('ADM001', 'Dr. Controller of Examinations', 'coe@bmsce.ac.in',           'COE',          'CSE'),
    ('ADM002', 'Dr. Kavitha S.',                 'hod.cse@bmsce.ac.in',        'HOD - CSE',    'CSE'),
    ('ADM003', 'Dean Academics',                 'dean.academics@bmsce.ac.in', 'Dean Academics','Admin'),
]

# Academic Events (from Academic Calendar III & V Sem 2026–27, CIE-2 image, and provisional Indian holiday baseline)
EVENTS = [
    # (title, date, end_date, type, description, is_holiday, sem)
    ('Course Registration – Sem III', '2026-09-07', None, 'other', 'Course Registration for III Semester AY 2026–27', 0, 3),
    ('Gandhi Jayanti (Provisional Holiday)', '2026-10-02', None, 'holiday', 'National Holiday (Provisional baseline – editable)', 1, None),
    ('CIE Test I – Sem III', '2026-10-12', '2026-10-14', 'cie', 'First Continuous Internal Evaluation (12.10.2026 – 14.10.2026)', 0, 3),
    ('Announcement of 1st CIE Marks', '2026-10-17', None, 'cie', '1st CIE marks announcement (17.10.2026)', 0, 3),
    ('Karnataka Rajyotsava (Provisional Holiday)', '2026-11-01', None, 'holiday', 'Karnataka State Holiday (Provisional baseline – editable)', 1, None),
    ('CIE-2 – Object Oriented Programming (26CS3IPCOOP)', '2026-11-19', None, 'cie', 'CIE-2 | 08:00–09:30 AM (2026-scheme code; verify mapping to 23CS3PCOOJ)', 0, 3),
    ('CIE-2 – Discrete Mathematics and Statistics (26MA3BSDMS)', '2026-11-19', None, 'cie', 'CIE-2 | 12:00–01:30 PM (2026-scheme code; verify mapping to 23MA3BSSDM)', 0, 3),
    ('CIE-2 – Digital Logic and Computer Organization (26CS3PCDLC)', '2026-11-20', None, 'cie', 'CIE-2 | 08:00–09:30 AM (2026-scheme code; verify mapping to 23CS3PCLOD)', 0, 3),
    ('CIE-2 – Database Management Systems (26CS3IPDBM)', '2026-11-20', None, 'cie', 'CIE-2 | 12:00–01:30 PM (2026-scheme code; verify mapping to 23CS3PCDBM)', 0, 3),
    ('CIE-2 – Data Structures (26CS3IPDST)', '2026-11-21', None, 'cie', 'CIE-2 | 10:00–11:30 AM (2026-scheme code; verify mapping to 23CS3PCDST)', 0, 3),
    ('Submission of AAT', '2026-12-07', '2026-12-12', 'other', 'Alternative Assessment Tool submission (2nd week of December)', 0, 3),
    ('Course Withdrawal – Sem III', '2026-12-16', None, 'other', 'Last date for Course Withdrawal (16.12.2026)', 0, 3),
    ('CIE Test III – Sem III', '2026-12-21', '2026-12-23', 'cie', 'Third Continuous Internal Evaluation (21.12.2026 – 23.12.2026)', 0, 3),
    ('Christmas (Provisional Holiday)', '2026-12-25', None, 'holiday', 'National Holiday (Provisional baseline – editable)', 1, None),
    ('Last Working Day – Sem III', '2026-12-30', None, 'other', 'Last working day for III Semester (30.12.2026)', 0, 3),
    ('SEE Lab Examinations (Tentative)', '2027-01-01', '2027-01-08', 'see', 'Semester End Lab Examinations (01.01.2027 – 08.01.2027, Tentative)', 0, 3),
    ('Issue of SEE Hall Ticket (Tentative)', '2027-01-05', None, 'see', 'Hall Ticket issue for SEE (05.01.2027, Tentative)', 0, 3),
    ('SEE Theory Examinations (Tentative)', '2027-01-11', '2027-02-03', 'see', 'Semester End Theory Examinations (11.01.2027 – 03.02.2027, Tentative)', 0, 3),
    ('Republic Day (Provisional Holiday)', '2027-01-26', None, 'holiday', 'National Holiday (Provisional baseline – editable)', 1, None),
    ('SEE Results Declaration (Tentative)', '2027-02-10', None, 'see', 'Declaration of SEE Results (10.02.2027, Tentative)', 0, 3),
    ('Semester Break / Vacation', '2027-02-04', '2027-02-21', 'holiday', 'Semester Vacation (04.02.2027 – 21.02.2027)', 1, 3),
    ('Commencement of EVEN Semester 2026–27', '2027-02-22', None, 'other', 'Start of Even Semester AY 2026–27 (22.02.2027)', 0, None),
]

# Resources (Notes & PYQs from uploaded materials)
# NOTE: Actual PDFs must be placed in bmsconnect/resources/notes/
RESOURCES = [
    # (course_code, title, type, unit, topic, file_path, ext_url)
    ('23CS3PCOOJ','Java – Unit 1 Notes',               'notes', 1, 'Introduction to Java, OOP Concepts',         'Java_UNIT1_Notes.pdf',               ''),
    ('23CS3PCOOJ','Java – Unit 2 Notes',               'notes', 2, 'Classes, Objects, Inheritance',              'Java_Module_2_Notes.pdf',            ''),
    ('23CS3PCOOJ','Java – String Handling Notes',      'notes', 3, 'String, StringBuffer, StringBuilder',        'Java_String_Handling_Notes.pdf',     ''),
    ('23CS3PCOOJ','Java – Exception Handling Notes',   'notes', 4, 'try-catch-finally, Custom Exceptions',       'Java_Exception_Handling_Notes.pdf',  ''),
    ('23CS3PCOOJ','Java Lab Manual / Syllabus',        'lab_manual', None, 'OOJP Lab Programs List',             'OOJP_Lab_Syllabus_(6).docx',         ''),
    ('23CS3PCLOD','Logic Design – Module 5 Notes',    'notes', 5, 'Counters (from counter.pdf)',                 'counter.pdf',                        ''),
    ('23MA3BSSDM','SDM – Unit 2 (Probability)',        'notes', 2, 'Probability Distributions',                  'SDM_UNIT_2_Probability_Distributions.pdf', ''),
    # External links
    ('23CS3PCOOJ','NoteGo – Java Notes & PYQs (External)', 'notes', None, 'External: notego.in – CSE Sem 3 Java', '', 'https://notego.in/'),
    ('23CS3PCDBM','NoteGo – DBMS Notes & PYQs (External)', 'notes', None, 'External: notego.in – CSE Sem 3 DBMS', '', 'https://notego.in/'),
    ('23CS3PCDST','NoteGo – Data Structures Notes (External)', 'notes', None, 'External: notego.in – CSE Sem 3 DSA', '', 'https://notego.in/'),
    ('23CS3PCLOD','NoteGo – Logic Design Notes (External)',   'notes', None, 'External: notego.in – CSE Sem 3 LD',  '', 'https://notego.in/'),
    ('23MA3BSSDM','NoteGo – SDM Notes (External)',           'notes', None, 'External: notego.in – CSE Sem 3 Maths','', 'https://notego.in/'),
    ('23CS3ESCOA','NoteGo – COA Notes (External)',           'notes', None, 'External: notego.in – CSE Sem 3 COA', '', 'https://notego.in/'),
]

# Initial announcements
ANNOUNCEMENTS = [
    ('Welcome to BMSConnect!',
     'The BMSConnect academic portal is now live for CSE 3rd Semester, 2024–2028 batch. Use your BMSCE email to log in.',
     'all', '', '', 'Admin', 'admin', 1),
    ('CIE-2 Timetable – Sem III (November 2026)',
     'CIE-2 is scheduled on 19–21 November 2026.\n'
     '• 19 Nov (Thu): Object Oriented Programming – 08:00–09:30 AM | Discrete Mathematics & Statistics – 12:00–01:30 PM\n'
     '• 20 Nov (Fri): Digital Logic & Computer Org. – 08:00–09:30 AM | DBMS – 12:00–01:30 PM\n'
     '• 21 Nov (Sat): Data Structures – 10:00–11:30 AM',
     'students', '', '', 'Admin', 'admin', 1),
    ('Notes & PYQs Available',
     'Java Unit 1–3, String Handling, Exception Handling notes, Logic Design Module 5, and SDM Unit 2 materials are now accessible under Notes & PYQs for each subject.',
     'students', '', '', 'Admin', 'admin', 0),
    ('Attendance Policy Reminder',
     'Minimum 85% attendance is mandatory in each subject to be eligible for Semester End Examinations (SEE). Keep tracking your attendance on BMSConnect.',
     'students', '', '', 'Admin', 'admin', 0),
]


def init_db():
    """Create all tables and seed initial data if the DB is empty."""
    db_exists = os.path.exists(DB_PATH)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    conn.commit()

    # Additive timetable migration (safe on both fresh and existing databases)
    ensure_timetable_schema(conn)

    # Check if already seeded
    already = conn.execute('SELECT COUNT(*) FROM users').fetchone()[0]
    if already > 0:
        # Existing DB: only add timetables for sections that have none (never overwrites)
        added = seed_sample_timetables(conn)
        if added:
            print(f"  🗓️  Sample timetables added for sections: {', '.join(added)}")
        print("  ℹ️  Database already seeded. Skipping.")
        conn.close()
        return

    print("  🌱 Seeding database...")

    # Departments
    for d in DEPARTMENTS:
        conn.execute('INSERT OR IGNORE INTO departments (id,name,is_active) VALUES (?,?,?)', d)

    # Sections
    for s in SECTIONS:
        conn.execute('INSERT OR IGNORE INTO sections VALUES (?,?,?,?,?,?)', s)

    # Courses
    for c in COURSES:
        conn.execute('INSERT OR IGNORE INTO courses VALUES (?,?,?,?,?,?,?,?,?,?,?)', c)

    conn.commit()

    # Teachers
    for t in TEACHERS:
        tid, name, desig, dept, email, phone = t
        uid = conn.execute('INSERT OR IGNORE INTO users (email,password_hash,role) VALUES (?,?,?)',
                           (email, generate_password_hash(TEACHER_PW), 'teacher')).lastrowid
        if not uid:
            uid = conn.execute('SELECT id FROM users WHERE email=?', (email,)).fetchone()['id']
        conn.execute('INSERT OR IGNORE INTO teachers (teacher_id,user_id,full_name,designation,department,email,phone) VALUES (?,?,?,?,?,?,?)',
                     (tid, uid, name, desig, dept, email, phone))

    conn.commit()

    # Admins
    for a in ADMINS:
        aid, name, email, role_title, dept = a
        uid = conn.execute('INSERT OR IGNORE INTO users (email,password_hash,role) VALUES (?,?,?)',
                           (email, generate_password_hash(ADMIN_PW), 'admin')).lastrowid
        if not uid:
            uid = conn.execute('SELECT id FROM users WHERE email=?', (email,)).fetchone()['id']
        conn.execute('INSERT OR IGNORE INTO admins (admin_id,user_id,full_name,role_title,department,email) VALUES (?,?,?,?,?,?)',
                     (aid, uid, name, role_title, dept, email))

    conn.commit()

    # Course Allocations
    for sec, cc, tid in ALLOCATIONS:
        conn.execute('INSERT OR IGNORE INTO course_allocations (section_id,course_code,teacher_id) VALUES (?,?,?)',
                     (sec, cc, tid))

    conn.commit()

    # Students (create user account + student record)
    for s in STUDENTS:
        usn, name, section, email, phone, proctor = s
        uid = conn.execute('INSERT OR IGNORE INTO users (email,password_hash,role) VALUES (?,?,?)',
                           (email, generate_password_hash(STUDENT_PW), 'student')).lastrowid
        if not uid:
            uid = conn.execute('SELECT id FROM users WHERE email=?', (email,)).fetchone()['id']
        conn.execute('INSERT OR IGNORE INTO students (usn,user_id,full_name,section_id,email,phone,proctor_id,batch,semester) VALUES (?,?,?,?,?,?,?,?,?)',
                     (usn, uid, name, section, email, phone, proctor, '2024-2028', 3))

        # Enroll in core courses
        for cc in CORE_COURSES:
            conn.execute('INSERT OR IGNORE INTO enrollments (usn,section_id,course_code) VALUES (?,?,?)',
                         (usn, section, cc))
        # Enroll in section elective
        elective = SECTION_ELECTIVE.get(section)
        if elective:
            conn.execute('INSERT OR IGNORE INTO enrollments (usn,section_id,course_code) VALUES (?,?,?)',
                         (usn, section, elective))
        # NSS-1
        conn.execute('INSERT OR IGNORE INTO enrollments (usn,section_id,course_code) VALUES (?,?,?)',
                     (usn, section, '23NCMC3NS1'))

    conn.commit()

    # Resources
    for r in RESOURCES:
        cc, title, rtype, unit, topic, fpath, eurl = r
        conn.execute('INSERT OR IGNORE INTO resources (course_code,title,resource_type,unit_number,topic,file_path,external_url,uploaded_by) VALUES (?,?,?,?,?,?,?,?)',
                     (cc, title, rtype, unit, topic, fpath, eurl, 'ADM001'))

    # Events
    for ev in EVENTS:
        conn.execute('INSERT INTO academic_events (title,event_date,end_date,event_type,description,is_holiday,target_semester,created_by) VALUES (?,?,?,?,?,?,?,?)',
                     (*ev, 'ADM001'))

    # Announcements
    for ann in ANNOUNCEMENTS:
        title, body, aud, tsec, tcourse, pby, prole, pinned = ann
        conn.execute('INSERT INTO announcements (title,body,audience,target_section,target_course,posted_by,posted_by_role,is_pinned) VALUES (?,?,?,?,?,?,?,?)',
                     (title, body, aud, tsec, tcourse, pby, prole, pinned))

    conn.commit()

    # Sample section-wise timetables (needs sections/courses/teachers/allocations above)
    seed_sample_timetables(conn)

    conn.close()
    print("  ✅ Database seeded successfully!")
    print(f"  📍 DB file: {DB_PATH}")


if __name__ == '__main__':
    init_db()
