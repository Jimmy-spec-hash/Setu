"""Unit, persistence, and API tests for Events & Competitions."""

from datetime import datetime
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from api.app import create_app
from core.events import EventManager
from core.graph import Graph
from storage.db import SQLiteStorage


class TestEventManager(unittest.TestCase):
    """Unit tests for core.events.EventManager."""

    def setUp(self) -> None:
        self.graph = Graph()
        for user in ["alice", "bob", "carol", "dave"]:
            self.graph.add_user(user)
        self.graph.add_edge("alice", "bob")
        self.graph.add_edge("alice", "carol")
        # dave is NOT connected to alice
        self.events = EventManager(self.graph)
        self.now = datetime(2026, 11, 15, 12, 0)

    def test_upcoming_heap_order_and_past_event_skipping(self) -> None:
        e_past_day = self.events.create_event(
            "Yesterday Talk", "Seminar", "Done", "2026-11-14", "10:00", "11:00", "Hall A", "alice"
        )
        e_past_time = self.events.create_event(
            "Morning Lab", "Workshop", "Ended", "2026-11-15", "09:00", "11:30", "Lab 1", "alice"
        )
        e_later = self.events.create_event(
            "Next Week Hack", "Hackathon", "24h", "2026-11-22", "09:00", "18:00", "Atrium", "bob"
        )
        e_soonest = self.events.create_event(
            "Afternoon Contest", "Competition", "CP", "2026-11-15", "14:00", "16:00", "Lab 2", "carol"
        )
        e_mid = self.events.create_event(
            "Tomorrow Club", "Club Event", "Meet", "2026-11-16", "17:00", "18:30", "Quad", "alice"
        )

        upcoming = self.events.upcoming_events(limit=10, now=self.now)
        self.assertEqual(
            [e["id"] for e in upcoming],
            [e_soonest["id"], e_mid["id"], e_later["id"]],
        )
        # Past events must not appear
        ids = {e["id"] for e in upcoming}
        self.assertNotIn(e_past_day["id"], ids)
        self.assertNotIn(e_past_time["id"], ids)

        # Calling upcoming again still returns the non-past events (reinserted cleanly)
        upcoming_again = self.events.upcoming_events(limit=2, now=self.now)
        self.assertEqual([e["id"] for e in upcoming_again], [e_soonest["id"], e_mid["id"]])

    def test_lazy_deletion_on_cancelled_event_and_organiser_only_delete(self) -> None:
        ev = self.events.create_event(
            "Temp Workshop", "Workshop", "Demo", "2026-11-20", "10:00", "12:00", "Hall", "alice"
        )
        ev2 = self.events.create_event(
            "Kept Seminar", "Seminar", "Talk", "2026-11-21", "10:00", "11:00", "Hall", "bob"
        )
        self.events.register("bob", ev["id"])

        # Non-organiser cannot delete
        ok_wrong, _ = self.events.delete_event(ev["id"], "bob")
        self.assertFalse(ok_wrong)
        self.assertIsNotNone(self.events.get_event(ev["id"]))

        # Organiser can delete; heap lazily skips deleted event
        ok_del, _ = self.events.delete_event(ev["id"], "alice")
        self.assertTrue(ok_del)
        self.assertIsNone(self.events.get_event(ev["id"]))
        upcoming = self.events.upcoming_events(limit=10, now=self.now)
        self.assertEqual([e["id"] for e in upcoming], [ev2["id"]])

    def test_calendar_month_grouping_and_search_by_type(self) -> None:
        e1 = self.events.create_event(
            "Late Slot", "Workshop", "W2", "2026-11-20", "15:00", "17:00", "R2", "alice"
        )
        e2 = self.events.create_event(
            "Early Slot", "Workshop", "W1", "2026-11-20", "09:00", "11:00", "R1", "bob"
        )
        self.events.create_event(
            "Dec Hack", "Hackathon", "H1", "2026-12-03", "10:00", "18:00", "Atrium", "carol"
        )

        nov = self.events.calendar_month(2026, 11)
        self.assertEqual(list(nov.keys()), ["2026-11-20"])
        self.assertEqual([e["id"] for e in nov["2026-11-20"]], [e2["id"], e1["id"]])

        workshops = self.events.search_events_by_type("Workshop", now=self.now)
        self.assertEqual([e["id"] for e in workshops], [e2["id"], e1["id"]])

    def test_register_unregister_duplicate_and_clash_detection(self) -> None:
        e1 = self.events.create_event(
            "Morning Hack", "Hackathon", "H1", "2026-11-20", "10:00", "13:00", "Hall 1", "alice"
        )
        e_overlap = self.events.create_event(
            "Noon Workshop", "Workshop", "W1", "2026-11-20", "12:00", "14:00", "Hall 2", "bob"
        )
        e_back_to_back = self.events.create_event(
            "Afternoon Seminar", "Seminar", "S1", "2026-11-20", "13:00", "15:00", "Hall 3", "carol"
        )

        ok1, _, w1 = self.events.register("alice", e1["id"])
        self.assertTrue(ok1)
        self.assertEqual(w1, [])

        # Duplicate registration rejected
        ok_dup, msg_dup, _ = self.events.register("alice", e1["id"])
        self.assertFalse(ok_dup)
        self.assertIn("already registered", msg_dup.lower())

        # Overlapping event warns yet still registers
        ok2, _, w2 = self.events.register("alice", e_overlap["id"])
        self.assertTrue(ok2)
        self.assertEqual(len(w2), 1)
        self.assertIn("Morning Hack", w2[0])
        self.assertIn("alice", self.events.attendees(e_overlap["id"]))

        # Unregister e_overlap, then back-to-back [13:00, 15:00] with [10:00, 13:00] does NOT clash
        ok_unreg, _ = self.events.unregister("alice", e_overlap["id"])
        self.assertTrue(ok_unreg)
        self.assertNotIn("alice", self.events.attendees(e_overlap["id"]))

        ok3, _, w3 = self.events.register("alice", e_back_to_back["id"])
        self.assertTrue(ok3)
        self.assertEqual(w3, [])

    def test_friends_going_intersects_graph_neighbours(self) -> None:
        ev = self.events.create_event(
            "Campus Cup", "Competition", "Contest", "2026-11-25", "10:00", "12:00", "Lab", "alice"
        )
        self.events.register("bob", ev["id"])
        self.events.register("carol", ev["id"])
        self.events.register("dave", ev["id"])  # dave is NOT connected to alice
        self.events.register("alice", ev["id"])

        self.assertEqual(self.events.friends_going("alice", ev["id"]), {"bob", "carol"})


class TestEventsPersistenceAndAPI(unittest.TestCase):
    """Integration tests for SQLite restart persistence and Flask /api/events routes."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "events_api.db")
        self.app = create_app(db_path=self.db_path)
        self.client = self.app.test_client()

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def _signup_and_login(self, username: str, name: str) -> dict[str, str]:
        self.client.post(
            "/api/signup",
            json={"username": username, "password": "pw", "name": name},
        )
        res = self.client.post("/api/login", json={"username": username, "password": "pw"})
        return {"Authorization": f"Bearer {res.get_json()['token']}"}

    def test_events_api_flow_and_restart_persistence(self) -> None:
        h_a = self._signup_and_login("alice", "Alice A")
        h_b = self._signup_and_login("bob", "Bob B")

        # Connect alice and bob
        self.client.post("/api/requests/send", headers=h_a, json={"to": "bob"})
        self.client.post("/api/requests/accept", headers=h_b, json={"from": "alice"})

        # Alice creates two future overlapping events
        r1 = self.client.post(
            "/api/events",
            headers=h_a,
            json={
                "title": "Future Hack",
                "type": "Hackathon",
                "description": "Build cool stuff",
                "date": "2099-05-10",
                "start_time": "10:00",
                "end_time": "14:00",
                "venue": "Atrium",
            },
        )
        self.assertEqual(r1.status_code, 201)
        ev1_id = r1.get_json()["event"]["id"]

        r2 = self.client.post(
            "/api/events",
            headers=h_a,
            json={
                "title": "Overlapping Workshop",
                "type": "Workshop",
                "description": "Tries",
                "date": "2099-05-10",
                "start_time": "12:00",
                "end_time": "15:00",
                "venue": "Room 201",
            },
        )
        self.assertEqual(r2.status_code, 201)
        ev2_id = r2.get_json()["event"]["id"]

        # Bob registers for ev1, then ev2 (gets clash warning)
        reg1 = self.client.post(f"/api/events/{ev1_id}/register", headers=h_b)
        self.assertEqual(reg1.status_code, 200)
        self.assertEqual(reg1.get_json()["warnings"], [])

        reg2 = self.client.post(f"/api/events/{ev2_id}/register", headers=h_b)
        self.assertEqual(reg2.status_code, 200)
        self.assertEqual(len(reg2.get_json()["warnings"]), 1)

        # Alice checks event details -> bob appears in friends_going
        det = self.client.get(f"/api/events/{ev1_id}", headers=h_a)
        self.assertEqual(det.status_code, 200)
        self.assertEqual(det.get_json()["event"]["friends_going"], ["bob"])

        # Calendar month & upcoming type filter
        cal = self.client.get("/api/events/calendar?year=2099&month=5", headers=h_a)
        self.assertEqual(len(cal.get_json()["days"]["2099-05-10"]), 2)

        up_ws = self.client.get("/api/events/upcoming?type=Workshop", headers=h_a)
        self.assertEqual([e["id"] for e in up_ws.get_json()["events"]], [ev2_id])

        # Bob cannot delete Alice's event -> 403
        self.assertEqual(
            self.client.delete(f"/api/events/{ev2_id}", headers=h_b).status_code, 403
        )

        # Restart app and verify events + attendees survived
        app2 = create_app(db_path=self.db_path)
        c2 = app2.test_client()
        tok2 = c2.post("/api/login", json={"username": "alice", "password": "pw"}).get_json()["token"]
        h2 = {"Authorization": f"Bearer {tok2}"}

        det2 = c2.get(f"/api/events/{ev1_id}", headers=h2).get_json()["event"]
        self.assertEqual(det2["attendee_count"], 1)
        self.assertEqual(det2["friends_going"], ["bob"])

        # Unregister & UI page smoke check
        tok_b2 = c2.post("/api/login", json={"username": "bob", "password": "pw"}).get_json()["token"]
        self.assertEqual(
            c2.post(
                f"/api/events/{ev1_id}/unregister",
                headers={"Authorization": f"Bearer {tok_b2}"},
            ).status_code,
            200,
        )
        with c2.get("/events") as ev_page:
            self.assertEqual(ev_page.status_code, 200)

        # Organiser deletes ev2 -> 200
        self.assertEqual(c2.delete(f"/api/events/{ev2_id}", headers=h2).status_code, 200)
        # Ensure SQLiteStorage load works cleanly standalone too
        storage_check = SQLiteStorage(self.db_path)
        self.assertEqual(len(storage_check.load_events()), 1)


if __name__ == "__main__":
    unittest.main()
