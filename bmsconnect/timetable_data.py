"""
BMSConnect – Section-wise timetable: schema migration + sample data.

* ensure_timetable_schema(conn)  -> idempotent, additive migration (never drops/overwrites).
* seed_sample_timetables(conn)   -> seeds a section ONLY if it has no timetable rows yet.

The grids below are SAMPLE schedules for the five seeded sections (3A-3E). They reuse the
period structure / timings of the supplied 3C4 reference timetable (8:00-8:55, 8:55-9:50,
break, 10:20-11:15, 11:15-12:10, 12:10-1:05, lunch, 2:00-2:55) but every section has its own
arrangement. Replace them with official data from the Admin -> Timetable screen.
"""

# ── Period structure (mirrors the supplied reference timetable) ───────────────
# (seq, period_no, label, start, end, is_break)
DEFAULT_PERIODS = [
    (1, 1,    'Period 1',    '08:00', '08:55', 0),
    (2, 2,    'Period 2',    '08:55', '09:50', 0),
    (3, None, 'BREAK',       '09:50', '10:20', 1),
    (4, 3,    'Period 3',    '10:20', '11:15', 0),
    (5, 4,    'Period 4',    '11:15', '12:10', 0),
    (6, 5,    'Period 5',    '12:10', '13:05', 0),
    (7, None, 'LUNCH BREAK', '13:05', '14:00', 1),
    (8, 6,    'Period 6',    '14:00', '14:55', 0),
]

EFFECTIVE_FROM = '2026-09-21'   # as printed on the reference timetable (WEF 21/09/2026)

DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday']

# ── Subject tokens -> (course_code, short_name) ──────────────────────────────
# 'EL' is the section's AE/SDC elective (resolved per section below).
TOKENS = {
    'DS': ('23CS3PCDST', 'DS'),
    'MA': ('23MA3BSSDM', 'SDM'),
    'OJ': ('23CS3PCOOJ', 'OOJ'),
    'LD': ('23CS3PCLOD', 'LD'),
    'DB': ('23CS3PCDBM', 'DBMS'),
    'CA': ('23CS3ESCOA', 'COA'),
    'US': ('23CS3PCUSP', 'USP'),
    'NC': ('23NCMC3NS1', 'NSS'),
}
ELECTIVE_SHORT = {'23CS3AEFWD': 'FWD', '23CS3AETEW': 'TEW', '23CS3AEASL': 'ASL'}
SECTION_ELECTIVE = {'3A': '23CS3AEFWD', '3B': '23CS3AEFWD', '3C': '23CS3AETEW',
                    '3D': '23CS3AEASL', '3E': '23CS3AEFWD'}

# ── Sample weekly grids ──────────────────────────────────────────────────────
# Each day lists tokens in period order (6 periods/day):
#   'XX'    one-period class      '--'  free period
#   'L:XX'  two-period lab block  'SM'  Seminar / Workshop / Proctor Meet
SAMPLE_GRIDS = {
    '3A': {
        'Monday':    ['DS', 'MA', 'L:DS', 'OJ', 'DB'],
        'Tuesday':   ['--', 'OJ', 'CA', 'LD', 'DB', 'DS'],
        'Wednesday': ['--', 'MA', 'DB', 'DS', 'SM', 'OJ'],
        'Thursday':  ['LD', 'CA', 'L:DB', 'MA', 'US'],
        'Friday':    ['DS', 'DB', 'L:OJ', 'LD', 'CA'],
        'Saturday':  ['--', '--', 'L:EL', '--', '--'],
    },
    '3B': {
        'Monday':    ['OJ', 'DB', 'L:DB', 'DS', 'MA'],
        'Tuesday':   ['DS', '--', 'LD', 'MA', 'OJ', 'CA'],
        'Wednesday': ['--', 'CA', 'L:DS', 'DB', 'SM'],
        'Thursday':  ['MA', 'OJ', 'DS', 'LD', 'DB', 'US'],
        'Friday':    ['DS', '--', 'L:OJ', 'MA', 'CA'],
        'Saturday':  ['--', 'US', 'L:EL', 'OJ', 'NC'],
    },
    '3C': {
        'Monday':    ['DB', 'OJ', 'MA', 'DS', 'CA', 'LD'],
        'Tuesday':   ['L:OJ', 'DB', 'DS', 'CA', '--'],
        'Wednesday': ['MA', '--', 'DS', 'L:DB', 'SM'],
        'Thursday':  ['CA', 'LD', 'OJ', 'DB', 'DS', 'US'],
        'Friday':    ['DS', 'MA', 'L:EL', 'OJ', 'DB'],
        'Saturday':  ['MA', 'US', 'L:DS', 'CA', 'NC'],
    },
    '3D': {
        'Monday':    ['L:DB', 'OJ', 'DS', 'MA', 'LD'],
        'Tuesday':   ['MA', 'CA', 'OJ', 'DB', 'DS', '--'],
        'Wednesday': ['DS', '--', 'L:OJ', 'MA', 'SM'],
        'Thursday':  ['OJ', 'DB', 'CA', 'LD', 'MA', 'US'],
        'Friday':    ['--', 'DS', 'L:DS', 'DB', 'CA'],
        'Saturday':  ['--', 'OJ', 'L:EL', '--', 'NC'],
    },
    '3E': {
        'Monday':    ['DS', 'DB', 'L:OJ', 'MA', 'LD'],
        'Tuesday':   ['LD', '--', 'DB', 'DS', 'OJ', 'CA'],
        'Wednesday': ['L:DS', 'OJ', 'MA', 'DB', 'SM'],
        'Thursday':  ['MA', 'CA', 'DS', 'L:DB', 'US'],
        'Friday':    ['OJ', '--', 'L:EL', 'CA', 'MA'],
        'Saturday':  ['DB', 'OJ', 'DS', 'LD', '--', 'NC'],
    },
}

# Lab rooms per section: {lab_token: room}
LAB_ROOMS = {
    '3A': {'DS': 'LAB 504', 'DB': '2F LAB 4', 'OJ': '2F LAB 4', 'EL': '2F LAB 5'},
    '3B': {'DS': 'LAB 505', 'DB': '2F LAB 3', 'OJ': '2F LAB 3', 'EL': '2F LAB 6'},
    '3C': {'DS': 'LAB 506', 'DB': '2F LAB 2', 'OJ': '2F LAB 1', 'EL': '2F LAB 5'},
    '3D': {'DS': 'LAB 504', 'DB': '2F LAB 1', 'OJ': '2F LAB 2', 'EL': '2F LAB 6'},
    '3E': {'DS': 'LAB 505', 'DB': '2F LAB 5', 'OJ': '2F LAB 4', 'EL': '2F LAB 3'},
}


# ── Helpers ──────────────────────────────────────────────────────────────────
def _initials(full_name):
    parts = [p for p in full_name.replace('.', ' ').split()
             if p.lower() not in ('dr', 'prof', 'ms', 'mr', 'mrs')]
    return ''.join(p[0].upper() for p in parts[:3]) or '--'


def _columns(conn, table):
    return {r[1] for r in conn.execute(f'PRAGMA table_info({table})').fetchall()}


def ensure_timetable_schema(conn):
    """Additive, idempotent migration. Existing columns / rows are never touched."""
    conn.execute('''CREATE TABLE IF NOT EXISTS timetable_periods (
        period_id INTEGER PRIMARY KEY AUTOINCREMENT,
        section_id TEXT NOT NULL,
        seq INTEGER NOT NULL,
        period_no INTEGER,
        label TEXT NOT NULL,
        start_time TEXT NOT NULL,
        end_time TEXT NOT NULL,
        is_break INTEGER DEFAULT 0,
        UNIQUE (section_id, seq),
        FOREIGN KEY (section_id) REFERENCES sections(section_id)
    )''')
    have = _columns(conn, 'timetable')
    additions = [
        ('period_no',    'INTEGER'),
        ('span',         'INTEGER DEFAULT 1'),
        ('subject_name', 'TEXT'),
        ('short_name',   'TEXT'),
        ('subject_code', 'TEXT'),
        ('faculty_name', 'TEXT'),
        ('batch_info',   'TEXT'),
    ]
    for name, ddl in additions:
        if name not in have:
            conn.execute(f'ALTER TABLE timetable ADD COLUMN {name} {ddl}')
    conn.execute('CREATE INDEX IF NOT EXISTS idx_tt_section_day ON timetable(section_id, day_of_week, period_no)')
    conn.commit()


def create_default_periods(conn, section_id):
    """Create the default period structure for a section that has none. Returns rows created."""
    if conn.execute('SELECT 1 FROM timetable_periods WHERE section_id=?', (section_id,)).fetchone():
        return 0
    for seq, pno, label, st, et, brk in DEFAULT_PERIODS:
        conn.execute('''INSERT INTO timetable_periods
                        (section_id,seq,period_no,label,start_time,end_time,is_break)
                        VALUES (?,?,?,?,?,?,?)''', (section_id, seq, pno, label, st, et, brk))
    return len(DEFAULT_PERIODS)


def _parse_day(tokens):
    """Expand a day's token list into [(period_no, span, token)] and validate it."""
    out, p = [], 1
    for tok in tokens:
        span = 2 if tok.startswith('L:') else 1
        out.append((p, span, tok))
        p += span
    if p - 1 != 6:
        raise ValueError(f'day does not fill 6 periods: {tokens}')
    return out


def seed_sample_timetables(conn):
    """Seed sample timetables for sections that currently have NO timetable rows."""
    seeded = []
    for sid, grid in SAMPLE_GRIDS.items():
        sec = conn.execute('SELECT section_id, room_number FROM sections WHERE section_id=?', (sid,)).fetchone()
        if not sec:
            continue
        if conn.execute('SELECT 1 FROM timetable WHERE section_id=? LIMIT 1', (sid,)).fetchone():
            continue                                   # never overwrite existing data
        create_default_periods(conn, sid)
        times = {r['period_no']: (r['start_time'], r['end_time'])
                 for r in conn.execute('SELECT period_no,start_time,end_time FROM timetable_periods '
                                       'WHERE section_id=? AND is_break=0', (sid,))}
        alloc = {r['course_code']: r['teacher_id'] for r in
                 conn.execute('SELECT course_code, teacher_id FROM course_allocations WHERE section_id=?', (sid,))}
        titles = {r['course_code']: r['course_title'] for r in conn.execute('SELECT course_code, course_title FROM courses')}
        tnames = {r['teacher_id']: r['full_name'] for r in conn.execute('SELECT teacher_id, full_name FROM teachers')}
        cse_ids = sorted(t for t in tnames if t.startswith('FAC') and int(t[3:]) <= 11)
        sec_idx = list(SAMPLE_GRIDS).index(sid)
        elective = SECTION_ELECTIVE[sid]

        for day, tokens in grid.items():
            for pno, span, tok in _parse_day(tokens):
                if tok == '--':
                    continue
                start, end = times[pno][0], times[pno + span - 1][1]
                is_lab = tok.startswith('L:')
                key = tok[2:] if is_lab else tok
                room, batch_info, tid = sec['room_number'], None, None

                if key == 'SM':
                    code, short, name, ctype = None, 'SEM', 'Seminar / Workshop / Proctor Meet', 'other'
                else:
                    if key == 'EL':
                        code, short = elective, ELECTIVE_SHORT[elective]
                    else:
                        code, short = TOKENS[key]
                    base = titles.get(code, short)
                    name = f'{base} Lab' if is_lab else base
                    ctype = 'lab' if is_lab else ('other' if key == 'NC' else 'lecture')
                    tid = alloc.get(code)
                    if is_lab:
                        room = LAB_ROOMS[sid][key]
                        # four batches, each with a faculty initial (first batch = allocated teacher)
                        pool = [tid] + [t for t in cse_ids if t != tid]
                        rot = (sec_idx * 3 + pno) % max(1, len(pool) - 4)
                        picks = [pool[0]] + pool[1 + rot: 4 + rot]
                        batch_info = ', '.join(f'B{i+1}-{_initials(tnames[t])}' for i, t in enumerate(picks))
                    if key == 'NC':
                        room = sec['room_number']

                conn.execute('''INSERT INTO timetable
                    (section_id, day_of_week, start_time, end_time, course_code, teacher_id, room,
                     slot_type, effective_from, period_no, span, subject_name, short_name,
                     subject_code, faculty_name, batch_info)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                    (sid, day, start, end, code, tid, room, ctype, EFFECTIVE_FROM, pno, span,
                     name, short, code, None, batch_info))
        seeded.append(sid)
    conn.commit()
    return seeded
