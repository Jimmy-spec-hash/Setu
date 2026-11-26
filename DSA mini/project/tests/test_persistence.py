"""Unit tests verifying SQLite persistence survives full app restarts."""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from core.auth import AuthManager
from core.feed import FeedManager
from core.graph import Graph
from core.requests_queue import RequestsQueue
from core.user_store import UserStore
from storage.db import SQLiteStorage


class TestSQLitePersistence(unittest.TestCase):
    """Simulate a full process restart and verify all in-memory structures restore."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "campus.db")

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def _new_app_state(self):
        storage = SQLiteStorage(self.db_path)
        user_store = UserStore()
        auth = AuthManager()
        graph = Graph()
        requests_queue = RequestsQueue(graph)
        feed = FeedManager(graph)
        return storage, user_store, auth, graph, requests_queue, feed

    def test_data_survives_restart(self) -> None:
        # ---- Session 1: Create users, connections, pending requests, and posts ----
        storage1, users1, auth1, graph1, rq1, feed1 = self._new_app_state()

        # Signup + profile creation + persistence
        for uname, pw, name, prog, yr, bio, skills in [
            ("alice", "alicePass1", "Alice Johnson", "B.Tech CSE", 2, "Systems", ["Python"]),
            ("bob", "bobPass1", "Bob Kumar", "B.Tech ECE", 3, "Robotics", ["C++"]),
            ("carol", "carolPass1", "Carol Verma", "B.Sc CS", 1, "Algorithms", ["Graphs"]),
            ("dave", "davePass1", "Dave Patel", "B.Tech IT", 4, "ML", ["PyTorch"]),
        ]:
            ok, _ = auth1.signup(uname, pw)
            self.assertTrue(ok)
            creds = auth1.get_credentials(uname)
            storage1.save_password(uname, creds[1], creds[0])

            users1.add_user(uname, name, prog, yr, bio, skills)
            storage1.save_user(users1.get_user(uname))
            graph1.add_user(uname)

        # Update Alice's profile and persist
        users1.update_profile("alice", name="Alice Nair", bio="Distributed Systems")
        storage1.save_user(users1.get_user("alice"))

        # Connection requests: alice -> bob (accepted), carol -> dave (pending FIFO),
        # bob -> dave (pending FIFO), carol -> alice (rejected), bob -> carol (cancelled)
        self.assertTrue(rq1.send_request("alice", "bob")[0])
        storage1.save_pending_request("alice", "bob")

        self.assertTrue(rq1.accept("bob", "alice")[0])
        storage1.save_connection("alice", "bob")
        storage1.delete_pending_request("alice", "bob")

        self.assertTrue(rq1.send_request("carol", "dave")[0])
        storage1.save_pending_request("carol", "dave")
        self.assertTrue(rq1.send_request("bob", "dave")[0])
        storage1.save_pending_request("bob", "dave")

        self.assertTrue(rq1.send_request("carol", "alice")[0])
        storage1.save_pending_request("carol", "alice")
        self.assertTrue(rq1.reject("alice", "carol")[0])
        storage1.delete_pending_request("carol", "alice")

        self.assertTrue(rq1.send_request("bob", "carol")[0])
        storage1.save_pending_request("bob", "carol")
        self.assertTrue(rq1.cancel("bob", "carol")[0])
        storage1.delete_pending_request("bob", "carol")

        # Posts: create 3, delete 1
        p1 = feed1.create_post("bob", "Hello campus!", timestamp=100.0)
        storage1.save_post(p1)
        p2 = feed1.create_post("bob", "Temporary post", timestamp=200.0)
        storage1.save_post(p2)
        p3 = feed1.create_post("bob", "Second real post", timestamp=300.0)
        storage1.save_post(p3)

        self.assertTrue(feed1.delete_post(p2["id"], "bob"))
        storage1.delete_post(p2["id"])

        # Discard Session 1 references to simulate process restart
        del storage1, users1, auth1, graph1, rq1, feed1

        # ---- Session 2: Fresh in-memory objects hydrated from SQLite ----
        storage2, users2, auth2, graph2, rq2, feed2 = self._new_app_state()
        storage2.load_all(users2, auth2, graph2, rq2, feed2)

        # 1. Users & updated profile restored
        alice = users2.get_user("alice")
        self.assertIsNotNone(alice)
        self.assertEqual(alice["name"], "Alice Nair")
        self.assertEqual(alice["bio"], "Distributed Systems")
        self.assertEqual(alice["skills"], ["Python"])

        # 2. Trie synchronized with loaded profiles (old last name "Johnson" absent)
        self.assertEqual(users2.trie.starts_with("nai"), ["alice"])
        self.assertEqual(users2.trie.starts_with("joh"), [])
        self.assertEqual(users2.trie.starts_with("kum"), ["bob"])

        # 3. Auth credentials work after restart
        token = auth2.login("alice", "alicePass1")
        self.assertIsNotNone(token)
        self.assertEqual(auth2.get_username(token), "alice")
        self.assertIsNone(auth2.login("alice", "wrongPass"))

        # 4. Graph edges restored
        self.assertTrue(graph2.are_connected("alice", "bob"))
        self.assertFalse(graph2.are_connected("alice", "carol"))
        self.assertEqual(graph2.degree_of_connection("alice", "bob"), 1)

        # 5. Pending requests restored in FIFO order (rejected/cancelled stayed deleted)
        self.assertEqual(rq2.list_incoming("dave"), ["carol", "bob"])
        self.assertEqual(rq2.list_outgoing("carol"), ["dave"])
        self.assertEqual(rq2.list_incoming("alice"), [])

        # 6. Posts & home feed restored (deleted post stayed gone)
        alice_feed = feed2.home_feed("alice")
        self.assertEqual([p["id"] for p in alice_feed], [p3["id"], p1["id"]])
        self.assertEqual([p["text"] for p in alice_feed], ["Second real post", "Hello campus!"])

        # Creating a new post after restart allocates a fresh non-colliding ID
        p4 = feed2.create_post("bob", "Post after restart", timestamp=400.0)
        self.assertGreater(p4["id"], p3["id"])
        storage2.save_post(p4)
        self.assertEqual(len(storage2.load_posts()), 3)


if __name__ == "__main__":
    unittest.main()
