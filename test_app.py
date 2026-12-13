import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from app import ZONE, create_app, database, release_no_shows


class BookingTests(unittest.TestCase):
    def setUp(self):
        storage = tempfile.TemporaryDirectory()
        self.addCleanup(storage.cleanup)
        self.path = Path(storage.name) / "test.db"
        self.start = int(datetime(2026, 11, 30, 10, tzinfo=ZONE).timestamp())
        self.now = self.start - 60
        self.app = create_app({
            "TESTING": True, "DATABASE": self.path,
            "CLOCK": lambda: self.now, "EXPIRY_WORKER": False,
        })
        self.assertEqual(self.app.test_cli_runner().invoke(args=["seed"]).exit_code, 0)
        self.alex = self.sign_in("alex")
        self.sam = self.sign_in("sam")

    def submit(self, client, url, **data):
        client.get("/")
        with client.session_transaction() as session:
            data["csrf"] = session["csrf"]
        return client.post(url, data=data, follow_redirects=True)

    def sign_in(self, name):
        client = self.app.test_client()
        response = self.submit(client, "/login", email=f"{name}@example.test", password="demo-study")
        self.assertEqual(response.status_code, 200)
        return client

    def test_overlap_and_room_availability(self):
        url = f"/slots/1/{self.start}/book"
        self.assertIn(b"Room booked.", self.submit(self.alex, url).data)
        self.assertIn(b"This slot is booked.", self.submit(self.sam, url).data)
        self.assertIn(b"Room booked.", self.submit(self.sam, f"/slots/2/{self.start}/book").data)

    def test_invalid_date_and_missing_csrf_are_rejected(self):
        self.assertEqual(self.alex.get("/?day=not-a-date").status_code, 400)
        self.assertEqual(self.alex.post("/logout").status_code, 400)

    def test_check_in_window_and_ownership(self):
        self.submit(self.alex, f"/slots/1/{self.start}/book")
        self.assertIn(b"Check-in is unavailable", self.submit(self.alex, "/bookings/1/check-in").data)
        self.now = self.start + 899
        self.assertIn(b"Check-in is unavailable", self.submit(self.sam, "/bookings/1/check-in").data)
        self.assertIn(b"Checked in.", self.submit(self.alex, "/bookings/1/check-in").data)
        release_no_shows(self.path, self.start + 900)
        self.assertIn(b"Checked in", self.alex.get("/bookings").data)

    def test_no_show_notifies_once_and_slot_can_be_rebooked(self):
        self.submit(self.alex, f"/slots/1/{self.start}/book")
        self.assertIn(b"on the waitlist", self.submit(self.sam, f"/slots/1/{self.start}/wait").data)
        self.now = self.start + 900
        release_no_shows(self.path, self.now)
        release_no_shows(self.path, self.now + 10)
        self.assertIn(b"Check-in is unavailable", self.submit(self.alex, "/bookings/1/check-in").data)
        self.assertIn(b"Released (no check-in)", self.alex.get("/bookings").data)
        self.assertIn(b"opened for", self.sam.get("/bookings").data)
        with database(self.path) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM outbox").fetchone()[0], 1)
        self.assertIn(b"Room booked.", self.submit(self.sam, f"/slots/1/{self.start}/book").data)

    def test_staff_permissions_and_room_management(self):
        self.assertEqual(self.alex.get("/staff").status_code, 403)
        staff = self.sign_in("staff")
        page = self.submit(staff, "/staff", name="Oak")
        self.assertIn(b"Oak", page.data)
        self.assertIn(b"Room updated.", self.submit(staff, "/staff", room_id="4").data)
        self.assertNotIn(b"Oak", self.alex.get("/").data)
        self.submit(self.alex, f"/slots/1/{self.start}/book")
        self.assertIn(b"Alex", staff.get("/staff").data)


if __name__ == "__main__":
    unittest.main()
