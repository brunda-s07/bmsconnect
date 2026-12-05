# BMSConnect – Section-wise Timetable

## Where it lives
* **Student:** Workspace → *Calendar* → **Class Timetable** tab (defaults to the student's own section; the dropdown lets them view others, read-only).
* **Admin:** Console → *Timetable* (click a class to edit, a ＋ cell to add, *Edit Period Timings*).
* **Teacher:** unchanged *My Timetable* page (now also shows the new slots, because `teacher_id` is stored).

## Database (additive migration – runs automatically on every start, never overwrites)
| Table | Purpose |
|---|---|
| `timetable` (existing) | + `period_no, span, subject_name, short_name, subject_code, faculty_name, batch_info`. Old columns/rows untouched. |
| `timetable_periods` (new) | Per-section period structure: `seq, period_no, label, start_time, end_time, is_break`. Break & lunch are rows here, not hardcoded. |

Branch comes from `sections.department_id`; faculty is a reference (`teacher_id`) with an optional free-text override; labs use `span=2` and `batch_info`.

## Adding a timetable for a NEW section
1. Add the section (e.g. `INSERT INTO sections VALUES ('3F','CSE - Section F',3,'2024-2028','PJ-501','CSE');` or add it to `SECTIONS` in `seed.py` for fresh installs). It appears in every dropdown immediately.
2. Admin → Timetable → pick the section → **Set up periods for this section** (creates the default 8:00–2:55 structure with break/lunch) → adjust with **Edit Period Timings** if needed.
3. Click ＋ cells to add classes (course auto-fills name, code and faculty from `course_allocations`). Labs: choose *Periods covered = 2*, type *Lab*, and fill *Batch-wise faculty*.
For bulk loading, add a grid to `SAMPLE_GRIDS` in `timetable_data.py` – a section is only seeded if it has **no** timetable rows yet.

## Notes
* Timetables for 3A–3E are **sample data** modelled on the supplied 3C4 timetable (same periods/timings). Replace with official data via the Admin screen.
* Subject codes use the DB's 23-scheme codes (the reference image uses 26-scheme codes) so they link with existing allocations/notes.
