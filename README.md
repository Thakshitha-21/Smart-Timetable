# Smart Timetable Generator

A web app that creates clash-free weekly academic timetables, built with Python, Flask and SQLite.

This is a rebuild of a team mini project, developed with AI assistance.

## Features

- Automatic timetable generation (5 days, 6 periods per day)
- Manual slot creation with clash detection
- Full, teacher-wise and class-wise timetable views
- Add, edit and delete teachers, subjects, class groups and rooms
- Sign-in and registration with hashed passwords
- Admin and viewer roles
- Dashboard-style interface

## Tech stack

Python, Flask, SQLite, REST APIs, HTML, CSS and JavaScript

## Getting started

```bash
git clone https://github.com/Thakshitha-21/Smart-Timetable.git
cd Smart-Timetable
pip install -r requirements.txt
flask --app app add-user admin admin
python app.py
```

Open http://127.0.0.1:5000. The `add-user` command asks you to set a password.

## Roles

| Role | Access |
|---|---|
| Admin | Manage data, add slots, generate and view timetables |
| Viewer | View timetables only |

Anyone who registers on the sign-in screen becomes a viewer. Admins are created only from the command line.

## Usage

1. Sign in as an admin.
2. Add teachers, rooms and class groups.
3. Add subjects, each with a teacher, class group and lessons per week.
4. Open **View Full Timetable** and click **Generate timetable**. This replaces the current timetable.

## How clashes are prevented

SQLite `UNIQUE` constraints stop a teacher, class group or room from being booked twice in the same period. The generator places the busiest subjects first in random slots, spreads them across the week and retries if it gets stuck.

## Running tests

```bash
python -m unittest -v test_app.py
```

## Limitations

- Intended for local use with Flask's development server
- Teacher availability, weekly hour limits and room capacity are not considered
- No multi-period sessions such as labs
