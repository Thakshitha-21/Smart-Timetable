import os
import tempfile
import unittest
from werkzeug.security import generate_password_hash

import app as timetable_app


class TimetableEditTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmpdir.name, "test.db")
        timetable_app.app.config["DB"] = self.db_path
        timetable_app.app.config["TESTING"] = True
        with timetable_app.app.app_context():
            con = timetable_app.db()
            con.execute(
                "INSERT INTO users(username, password, role) VALUES(?,?,?)",
                ("admin", generate_password_hash("adminpass"), "admin"),
            )
            con.execute(
                "INSERT INTO users(username, password, role) VALUES(?,?,?)",
                ("viewer", generate_password_hash("viewerpass"), "viewer"),
            )
            con.commit()
        self.client = timetable_app.app.test_client()

    def tearDown(self):
        self.tmpdir.cleanup()

    def login(self, username, password):
        res = self.client.post("/api/login", json={"username": username, "password": password})
        self.assertEqual(res.status_code, 200)

    def test_edit_teacher_room_class_subject(self):
        self.login("admin", "adminpass")

        t1 = self.client.post("/api/teachers", json={"name": "Dr. Smith"}).get_json()["id"]
        t2 = self.client.post("/api/teachers", json={"name": "Prof. Lee"}).get_json()["id"]
        c1 = self.client.post("/api/classes", json={"name": "CS-101"}).get_json()["id"]
        c2 = self.client.post("/api/classes", json={"name": "CS-102"}).get_json()["id"]
        r1 = self.client.post("/api/rooms", json={"name": "Room A"}).get_json()["id"]
        s1 = self.client.post(
            "/api/subjects",
            json={"name": "Math", "teacher_id": t1, "class_id": c1, "per_week": 3},
        ).get_json()["id"]

        # Edit teacher, class, room, and subject
        self.assertEqual(self.client.put(f"/api/teachers/{t1}", json={"name": "  Dr. A. Smith  "}).status_code, 200)
        self.assertEqual(self.client.put(f"/api/classes/{c1}", json={"name": "CS-101A"}).status_code, 200)
        self.assertEqual(self.client.put(f"/api/rooms/{r1}", json={"name": "Room 101"}).status_code, 200)
        self.assertEqual(
            self.client.put(
                f"/api/subjects/{s1}",
                json={"name": "Discrete Math", "teacher_id": t2, "class_id": c2, "per_week": 4},
            ).status_code,
            200,
        )

        teachers = {x["id"]: x["name"] for x in self.client.get("/api/teachers").get_json()}
        classes = {x["id"]: x["name"] for x in self.client.get("/api/classes").get_json()}
        rooms = {x["id"]: x["name"] for x in self.client.get("/api/rooms").get_json()}
        subj = self.client.get("/api/subjects").get_json()[0]

        self.assertEqual(teachers[t1], "Dr. A. Smith")
        self.assertEqual(classes[c1], "CS-101A")
        self.assertEqual(rooms[r1], "Room 101")
        self.assertEqual((subj["name"], subj["teacher_id"], subj["class_id"], subj["per_week"]), ("Discrete Math", t2, c2, 4))

    def test_edit_validation_and_roles(self):
        self.login("admin", "adminpass")
        t1 = self.client.post("/api/teachers", json={"name": "Dr. Smith"}).get_json()["id"]
        c1 = self.client.post("/api/classes", json={"name": "CS-101"}).get_json()["id"]
        s1 = self.client.post(
            "/api/subjects",
            json={"name": "Math", "teacher_id": t1, "class_id": c1, "per_week": 3},
        ).get_json()["id"]

        # Blank name and invalid per_week rejected with 400
        self.assertEqual(self.client.put(f"/api/teachers/{t1}", json={"name": "   "}).status_code, 400)
        self.assertEqual(
            self.client.put(
                f"/api/subjects/{s1}",
                json={"name": "Math", "teacher_id": t1, "class_id": c1, "per_week": 0},
            ).status_code,
            400,
        )
        self.assertEqual(self.client.put("/api/teachers/9999", json={"name": "Nobody"}).status_code, 404)

        # Viewer cannot edit
        self.login("viewer", "viewerpass")
        self.assertEqual(self.client.put(f"/api/teachers/{t1}", json={"name": "Hacked"}).status_code, 403)


class TimetableRegistrationTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmpdir.name, "test.db")
        timetable_app.app.config["DB"] = self.db_path
        timetable_app.app.config["TESTING"] = True
        with timetable_app.app.app_context():
            con = timetable_app.db()
            con.execute(
                "INSERT INTO users(username, password, role) VALUES(?,?,?)",
                ("Admin", generate_password_hash("existingpass"), "admin"),
            )
            con.commit()
        self.client = timetable_app.app.test_client()

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_successful_signup_and_case_insensitive_login(self):
        res = self.client.post("/api/register", json={"username": "  New_User1  ", "password": "strongpass1"})
        self.assertEqual(res.status_code, 201)

        with timetable_app.app.app_context():
            row = timetable_app.db().execute("SELECT username, role FROM users WHERE username='new_user1'").fetchone()
            self.assertIsNotNone(row)
            self.assertEqual(row["role"], "viewer")

        # Login ignores username case
        login_res = self.client.post("/api/login", json={"username": "NEW_USER1", "password": "strongpass1"})
        self.assertEqual(login_res.status_code, 200)
        me = self.client.get("/api/me").get_json()
        self.assertEqual(me, {"username": "new_user1", "role": "viewer"})

        # Existing account also works case-insensitively
        existing_login = self.client.post("/api/login", json={"username": "admin", "password": "existingpass"})
        self.assertEqual(existing_login.status_code, 200)
        self.assertEqual(self.client.get("/api/me").get_json()["role"], "admin")

    def test_duplicate_username_rejected_without_overwrite(self):
        # Attempt to register with same name (different case) as existing 'Admin'
        res = self.client.post("/api/register", json={"username": "admin", "password": "hackedpass1"})
        self.assertEqual(res.status_code, 409)
        self.assertIn("taken", res.get_json()["error"].lower())

        # Original password and role must still work
        self.assertEqual(
            self.client.post("/api/login", json={"username": "Admin", "password": "hackedpass1"}).status_code,
            401,
        )
        self.assertEqual(
            self.client.post("/api/login", json={"username": "Admin", "password": "existingpass"}).status_code,
            200,
        )

    def test_weak_password_and_invalid_username(self):
        self.assertEqual(
            self.client.post("/api/register", json={"username": "validuser", "password": "short"}).status_code,
            400,
        )
        self.assertEqual(
            self.client.post("/api/register", json={"username": "ab", "password": "longenough1"}).status_code,
            400,
        )
        self.assertEqual(
            self.client.post("/api/register", json={"username": "bad-user!", "password": "longenough1"}).status_code,
            400,
        )

    def test_register_ignores_admin_role_attempt(self):
        res = self.client.post(
            "/api/register",
            json={"username": "sneaky", "password": "password123", "role": "admin"},
        )
        self.assertEqual(res.status_code, 201)
        self.assertEqual(
            self.client.post("/api/login", json={"username": "sneaky", "password": "password123"}).status_code,
            200,
        )
        self.assertEqual(self.client.get("/api/me").get_json()["role"], "viewer")
        self.assertEqual(self.client.post("/api/teachers", json={"name": "Nope"}).status_code, 403)

    def test_add_user_cli_lowercases_without_case_duplicate(self):
        runner = timetable_app.app.test_cli_runner()
        result = runner.invoke(timetable_app.add_user, ["Admin", "admin", "--password", "newpass123"])
        self.assertEqual(result.exit_code, 0)
        with timetable_app.app.app_context():
            rows = timetable_app.db().execute("SELECT username, role FROM users WHERE LOWER(username)='admin'").fetchall()
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["username"], "admin")


if __name__ == "__main__":
    unittest.main()
