-- ============================================================
-- BMSConnect – MySQL Schema (Production)
-- Migrate from SQLite by running this in MySQL after setup
-- ============================================================

CREATE DATABASE IF NOT EXISTS bmsconnect CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE bmsconnect;

-- Departments
CREATE TABLE IF NOT EXISTS departments (
    id VARCHAR(20) PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    is_active BOOLEAN DEFAULT TRUE
);

-- Sections
CREATE TABLE IF NOT EXISTS sections (
    section_id VARCHAR(10) PRIMARY KEY,
    section_name VARCHAR(50) NOT NULL,
    semester INT NOT NULL,
    batch VARCHAR(20) NOT NULL,
    room_number VARCHAR(20),
    department_id VARCHAR(20) DEFAULT 'CSE'
);

-- Courses
CREATE TABLE IF NOT EXISTS courses (
    course_code VARCHAR(20) PRIMARY KEY,
    course_title VARCHAR(150) NOT NULL,
    category VARCHAR(20),
    ltp VARCHAR(10),
    credits INT DEFAULT 0,
    hours_per_week INT DEFAULT 0,
    is_elective BOOLEAN DEFAULT FALSE,
    department_id VARCHAR(20) DEFAULT 'CSE',
    -- CIE components (configurable per course)
    cie_max INT DEFAULT 50,
    see_max INT DEFAULT 100,
    see_reduced_max INT DEFAULT 50
);

-- Users (all roles)
CREATE TABLE IF NOT EXISTS users (
    id INT AUTO_INCREMENT PRIMARY KEY,
    email VARCHAR(150) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role ENUM('student','teacher','admin') NOT NULL,
    is_active BOOLEAN DEFAULT TRUE,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    last_login DATETIME
);

-- Teachers
CREATE TABLE IF NOT EXISTS teachers (
    teacher_id VARCHAR(20) PRIMARY KEY,
    user_id INT,
    full_name VARCHAR(100) NOT NULL,
    designation VARCHAR(100),
    department VARCHAR(50),
    email VARCHAR(150) UNIQUE NOT NULL,
    phone VARCHAR(15),
    is_active BOOLEAN DEFAULT TRUE,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
);

-- Students
CREATE TABLE IF NOT EXISTS students (
    usn VARCHAR(20) PRIMARY KEY,
    user_id INT,
    full_name VARCHAR(100) NOT NULL,
    section_id VARCHAR(10),
    email VARCHAR(150) UNIQUE NOT NULL,
    phone VARCHAR(15),
    proctor_id VARCHAR(20),
    batch VARCHAR(20) DEFAULT '2024-2028',
    semester INT DEFAULT 3,
    account_status ENUM('Active','Inactive') DEFAULT 'Active',
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL,
    FOREIGN KEY (section_id) REFERENCES sections(section_id),
    FOREIGN KEY (proctor_id) REFERENCES teachers(teacher_id)
);

-- Admins
CREATE TABLE IF NOT EXISTS admins (
    admin_id VARCHAR(20) PRIMARY KEY,
    user_id INT,
    full_name VARCHAR(100) NOT NULL,
    role_title VARCHAR(100),
    department VARCHAR(50),
    email VARCHAR(150) UNIQUE NOT NULL,
    is_active BOOLEAN DEFAULT TRUE,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
);

-- Course Allocations (teacher → section → course)
CREATE TABLE IF NOT EXISTS course_allocations (
    allocation_id INT AUTO_INCREMENT PRIMARY KEY,
    section_id VARCHAR(10) NOT NULL,
    course_code VARCHAR(20) NOT NULL,
    teacher_id VARCHAR(20) NOT NULL,
    academic_year VARCHAR(20) DEFAULT '2026-27',
    semester INT DEFAULT 3,
    FOREIGN KEY (section_id) REFERENCES sections(section_id),
    FOREIGN KEY (course_code) REFERENCES courses(course_code),
    FOREIGN KEY (teacher_id) REFERENCES teachers(teacher_id),
    UNIQUE KEY unique_alloc (section_id, course_code, academic_year)
);

-- Enrollments (student → course)
CREATE TABLE IF NOT EXISTS enrollments (
    enrollment_id INT AUTO_INCREMENT PRIMARY KEY,
    usn VARCHAR(20) NOT NULL,
    section_id VARCHAR(10) NOT NULL,
    course_code VARCHAR(20) NOT NULL,
    academic_year VARCHAR(20) DEFAULT '2026-27',
    FOREIGN KEY (usn) REFERENCES students(usn),
    FOREIGN KEY (course_code) REFERENCES courses(course_code),
    UNIQUE KEY unique_enroll (usn, course_code, academic_year)
);

-- Attendance (per student per course per date)
CREATE TABLE IF NOT EXISTS attendance (
    id INT AUTO_INCREMENT PRIMARY KEY,
    usn VARCHAR(20) NOT NULL,
    course_code VARCHAR(20) NOT NULL,
    section_id VARCHAR(10) NOT NULL,
    date DATE NOT NULL,
    status ENUM('present','absent','od','medical') DEFAULT 'absent',
    marked_by VARCHAR(20),
    marked_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (usn) REFERENCES students(usn),
    FOREIGN KEY (course_code) REFERENCES courses(course_code),
    UNIQUE KEY unique_att (usn, course_code, date)
);

-- CIE Marks (component-wise)
CREATE TABLE IF NOT EXISTS cie_marks (
    id INT AUTO_INCREMENT PRIMARY KEY,
    usn VARCHAR(20) NOT NULL,
    course_code VARCHAR(20) NOT NULL,
    component VARCHAR(50) NOT NULL,  -- 'CIE1','CIE2','AAT','LAB','ASSIGNMENT'
    max_marks DECIMAL(5,2) DEFAULT 50,
    obtained_marks DECIMAL(5,2),
    entered_by VARCHAR(20),
    entered_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    published BOOLEAN DEFAULT FALSE,
    FOREIGN KEY (usn) REFERENCES students(usn),
    FOREIGN KEY (course_code) REFERENCES courses(course_code),
    UNIQUE KEY unique_cie (usn, course_code, component)
);

-- Assignments
CREATE TABLE IF NOT EXISTS assignments (
    assignment_id INT AUTO_INCREMENT PRIMARY KEY,
    course_code VARCHAR(20) NOT NULL,
    section_id VARCHAR(10) NOT NULL,
    teacher_id VARCHAR(20) NOT NULL,
    title VARCHAR(255) NOT NULL,
    description TEXT,
    due_date DATE,
    max_marks DECIMAL(5,2) DEFAULT 10,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    is_active BOOLEAN DEFAULT TRUE,
    FOREIGN KEY (course_code) REFERENCES courses(course_code),
    FOREIGN KEY (teacher_id) REFERENCES teachers(teacher_id)
);

-- Submissions
CREATE TABLE IF NOT EXISTS submissions (
    submission_id INT AUTO_INCREMENT PRIMARY KEY,
    assignment_id INT NOT NULL,
    usn VARCHAR(20) NOT NULL,
    submission_text TEXT,
    file_path VARCHAR(500),
    link_url VARCHAR(500),
    submitted_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    status ENUM('submitted','under_evaluation','evaluated','late') DEFAULT 'submitted',
    marks_obtained DECIMAL(5,2),
    feedback TEXT,
    evaluated_by VARCHAR(20),
    evaluated_at DATETIME,
    FOREIGN KEY (assignment_id) REFERENCES assignments(assignment_id),
    FOREIGN KEY (usn) REFERENCES students(usn),
    UNIQUE KEY unique_sub (assignment_id, usn)
);

-- Resources (Notes & PYQs)
CREATE TABLE IF NOT EXISTS resources (
    resource_id INT AUTO_INCREMENT PRIMARY KEY,
    course_code VARCHAR(20),
    title VARCHAR(255) NOT NULL,
    resource_type ENUM('notes','pyq','syllabus','lab_manual','other') DEFAULT 'notes',
    unit_number INT,
    topic VARCHAR(255),
    file_path VARCHAR(500),
    external_url VARCHAR(500),
    uploaded_by VARCHAR(20),
    uploaded_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    is_visible BOOLEAN DEFAULT TRUE
);

-- Announcements
CREATE TABLE IF NOT EXISTS announcements (
    announcement_id INT AUTO_INCREMENT PRIMARY KEY,
    title VARCHAR(255) NOT NULL,
    body TEXT,
    audience ENUM('all','students','teachers','admin','section') DEFAULT 'all',
    target_section VARCHAR(10),
    target_course VARCHAR(20),
    posted_by VARCHAR(50),
    posted_by_role VARCHAR(20),
    posted_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    is_pinned BOOLEAN DEFAULT FALSE,
    is_active BOOLEAN DEFAULT TRUE
);

-- Academic Events / Calendar
CREATE TABLE IF NOT EXISTS academic_events (
    event_id INT AUTO_INCREMENT PRIMARY KEY,
    title VARCHAR(255) NOT NULL,
    event_date DATE NOT NULL,
    end_date DATE,
    event_type ENUM('holiday','cie','see','exam','college_event','holiday_compensatory','other') DEFAULT 'other',
    description TEXT,
    is_holiday BOOLEAN DEFAULT FALSE,
    target_semester INT,
    created_by VARCHAR(50),
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- Timetable
CREATE TABLE IF NOT EXISTS timetable (
    timetable_id INT AUTO_INCREMENT PRIMARY KEY,
    section_id VARCHAR(10) NOT NULL,
    day_of_week VARCHAR(10) NOT NULL,
    start_time TIME NOT NULL,
    end_time TIME NOT NULL,
    course_code VARCHAR(20),
    teacher_id VARCHAR(20),
    room VARCHAR(30),
    slot_type ENUM('lecture','lab','tutorial','break','other') DEFAULT 'lecture',
    effective_from DATE,
    -- Section-wise timetable additions (nullable => backward compatible with older rows)
    period_no INT NULL,              -- links to timetable_periods.period_no (NULL = free-time legacy slot)
    span INT DEFAULT 1,              -- number of consecutive periods covered (2 for a lab block)
    subject_name VARCHAR(150),
    short_name VARCHAR(10),
    subject_code VARCHAR(20),
    faculty_name VARCHAR(100),       -- optional free-text override of the linked teacher
    batch_info VARCHAR(255),         -- lab batch-wise faculty, e.g. 'B1-PSV, B2-PSV, B3-AG, B4-SA'
    FOREIGN KEY (section_id) REFERENCES sections(section_id),
    INDEX idx_tt_section_day (section_id, day_of_week, period_no)
);

-- Period structure per section (timings, breaks and lunch are data, not hardcoded)
CREATE TABLE IF NOT EXISTS timetable_periods (
    period_id INT AUTO_INCREMENT PRIMARY KEY,
    section_id VARCHAR(10) NOT NULL,
    seq INT NOT NULL,                -- display order, includes breaks
    period_no INT NULL,              -- NULL for break / lunch rows
    label VARCHAR(40) NOT NULL,
    start_time TIME NOT NULL,
    end_time TIME NOT NULL,
    is_break BOOLEAN DEFAULT FALSE,
    UNIQUE KEY unique_period (section_id, seq),
    FOREIGN KEY (section_id) REFERENCES sections(section_id)
);

-- Activity Points
CREATE TABLE IF NOT EXISTS activity_points (
    activity_id INT AUTO_INCREMENT PRIMARY KEY,
    usn VARCHAR(20) NOT NULL,
    activity_name VARCHAR(255) NOT NULL,
    points INT DEFAULT 0,
    activity_date DATE,
    certificate_path VARCHAR(500),
    verified BOOLEAN DEFAULT FALSE,
    verified_by VARCHAR(20),
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (usn) REFERENCES students(usn)
);
