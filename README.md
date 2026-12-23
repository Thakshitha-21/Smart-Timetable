# Smart Timetable Generator
Flask + SQLite app that builds clash-free weekly timetables (5 days, 6 periods).

## Run
    pip install -r requirements.txt
    flask --app app add-user admin admin
    flask --app app add-user student viewer
    python app.py
Open http://127.0.0.1:5000

## API
`GET/POST /api/<entity>`, `PUT/DELETE /api/<entity>/<id>` for teachers, rooms, classes, subjects, lessons.
`POST /api/generate` rebuilds the timetable (replaces manual lessons).

## How clashes are prevented
UNIQUE constraints on (day, period) with teacher, class and room. The generator
places the busiest subjects first, in random slots, and retries up to 200 times.

## Limits
No teacher availability, no multi-period labs. For local use.

## Roles
Admins manage data and generate timetables. Viewers can only view. Passwords are hashed.
