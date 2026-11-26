"""Integration tests for the Flask REST API in api.app."""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from api.app import create_app


class TestFlaskAPI(unittest.TestCase):
    """End-to-end tests covering all REST endpoints, auth, status codes, and persistence."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "test_api.db")
        self.app = create_app(db_path=self.db_path)
        self.client = self.app.test_client()

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def _signup(self, username: str, password: str, name: str, **extra) -> tuple:
        payload = {"username": username, "password": password, "name": name, **extra}
        res = self.client.post("/api/signup", json=payload)
        return res.status_code, res.get_json()

    def _login(self, username: str, password: str) -> str:
        res = self.client.post(
            "/api/login", json={"username": username, "password": password}
        )
        self.assertEqual(res.status_code, 200)
        return res.get_json()["token"]

    @staticmethod
    def _auth_header(token: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {token}"}

    def test_auth_signup_login_logout_and_validation(self) -> None:
        # Missing fields -> 400
        res_bad = self.client.post("/api/signup", json={"username": "alice"})
        self.assertEqual(res_bad.status_code, 400)

        # Signup -> 201
        status, body = self._signup("alice", "pass123", "Alice Nair", programme="CSE")
        self.assertEqual(status, 201)
        self.assertEqual(body["user"]["username"], "alice")

        # Duplicate signup -> 409
        dup_status, _ = self._signup("alice", "other", "Alice")
        self.assertEqual(dup_status, 409)

        # Wrong password -> 401
        bad_login = self.client.post(
            "/api/login", json={"username": "alice", "password": "wrong"}
        )
        self.assertEqual(bad_login.status_code, 401)

        # Valid login -> 200 + token
        token = self._login("alice", "pass123")

        # Protected endpoint without token -> 401
        self.assertEqual(self.client.get("/api/profile").status_code, 401)

        # Protected endpoint with token -> 200
        self.assertEqual(
            self.client.get("/api/profile", headers=self._auth_header(token)).status_code,
            200,
        )

        # Logout invalidates token
        res_out = self.client.post("/api/logout", headers=self._auth_header(token))
        self.assertEqual(res_out.status_code, 200)
        self.assertEqual(
            self.client.get("/api/profile", headers=self._auth_header(token)).status_code,
            401,
        )

    def test_profile_and_prefix_search(self) -> None:
        self._signup("alice", "pass1", "Alice Johnson", year=2, skills=["Python"])
        self._signup("bob", "pass2", "Bob Johnson", year=3, skills=["C++"])
        token = self._login("alice", "pass1")
        hdr = self._auth_header(token)

        # Update own profile
        res_upd = self.client.put(
            "/api/profile",
            headers=hdr,
            json={"name": "Alice Nair", "bio": "DSA enthusiast", "skills": ["Python", "Flask"]},
        )
        self.assertEqual(res_upd.status_code, 200)
        self.assertEqual(res_upd.get_json()["user"]["name"], "Alice Nair")

        # Search by updated name word and old name word
        res_nai = self.client.get("/api/search?prefix=nai", headers=hdr)
        self.assertEqual(res_nai.status_code, 200)
        self.assertEqual([u["username"] for u in res_nai.get_json()["results"]], ["alice"])

        res_john = self.client.get("/api/search?prefix=john", headers=hdr)
        self.assertEqual([u["username"] for u in res_john.get_json()["results"]], ["bob"])

        # Missing prefix or unknown profile
        self.assertEqual(self.client.get("/api/search", headers=hdr).status_code, 400)
        self.assertEqual(self.client.get("/api/profile/ghost", headers=hdr).status_code, 404)

    def test_connections_requests_graph_queries_and_posts(self) -> None:
        for u, n in [("alice", "Alice"), ("bob", "Bob"), ("carol", "Carol"), ("dave", "Dave")]:
            self._signup(u, "pw", n)

        t_a = self._auth_header(self._login("alice", "pw"))
        t_b = self._auth_header(self._login("bob", "pw"))
        t_c = self._auth_header(self._login("carol", "pw"))
        t_d = self._auth_header(self._login("dave", "pw"))

        # Connect alice-bob, bob-carol, alice-dave, dave-carol (diamond for mutuals/suggestions)
        # First test cancel and reject too:
        self.assertEqual(
            self.client.post("/api/requests/send", headers=t_a, json={"to": "carol"}).status_code,
            201,
        )
        self.assertEqual(
            self.client.post("/api/requests/cancel", headers=t_a, json={"to": "carol"}).status_code,
            200,
        )
        self.assertEqual(
            self.client.post("/api/requests/send", headers=t_c, json={"to": "alice"}).status_code,
            201,
        )
        self.assertEqual(
            self.client.post("/api/requests/reject", headers=t_a, json={"from": "carol"}).status_code,
            200,
        )

        # Build accepted edges: alice-bob, bob-carol, alice-dave, dave-carol
        for s_hdr, r_hdr, s_name, r_name in [
            (t_a, t_b, "alice", "bob"),
            (t_b, t_c, "bob", "carol"),
            (t_a, t_d, "alice", "dave"),
            (t_d, t_c, "dave", "carol"),
        ]:
            self.assertEqual(
                self.client.post("/api/requests/send", headers=s_hdr, json={"to": r_name}).status_code,
                201,
            )
            self.assertEqual(
                self.client.post("/api/requests/accept", headers=r_hdr, json={"from": s_name}).status_code,
                200,
            )

        # My connections, mutuals, degree, path, suggestions
        conns = self.client.get("/api/connections", headers=t_a).get_json()["connections"]
        self.assertEqual(conns, ["bob", "dave"])

        mutuals = self.client.get("/api/mutuals/carol", headers=t_a).get_json()
        self.assertEqual(mutuals["mutuals"], ["bob", "dave"])
        self.assertEqual(mutuals["count"], 2)

        deg = self.client.get("/api/degree/carol", headers=t_a).get_json()["degree"]
        self.assertEqual(deg, 2)

        path = self.client.get("/api/path/carol", headers=t_a).get_json()["path"]
        self.assertEqual(len(path), 3)
        self.assertEqual(path[0], "alice")
        self.assertEqual(path[-1], "carol")

        sugg = self.client.get("/api/suggestions?k=5", headers=t_a).get_json()["suggestions"]
        self.assertEqual([s["username"] for s in sugg], ["carol"])
        self.assertEqual(sugg[0]["mutual_count"], 2)

        # Remove connection alice-dave
        self.assertEqual(
            self.client.delete("/api/connections/dave", headers=t_a).status_code, 200
        )
        self.assertEqual(
            self.client.get("/api/connections", headers=t_a).get_json()["connections"],
            ["bob"],
        )

        # Posts & feed
        p_res = self.client.post("/api/posts", headers=t_b, json={"text": "Bob's post"})
        self.assertEqual(p_res.status_code, 201)
        post_id = p_res.get_json()["post"]["id"]

        my_posts = self.client.get("/api/posts/me", headers=t_b).get_json()["posts"]
        self.assertEqual(len(my_posts), 1)

        feed = self.client.get("/api/feed?limit=10", headers=t_a).get_json()["feed"]
        self.assertEqual([p["text"] for p in feed], ["Bob's post"])

        # Alice cannot delete Bob's post -> 403
        self.assertEqual(
            self.client.delete(f"/api/posts/{post_id}", headers=t_a).status_code, 403
        )
        # Bob deletes own post -> 200; deleting again -> 404
        self.assertEqual(
            self.client.delete(f"/api/posts/{post_id}", headers=t_b).status_code, 200
        )
        self.assertEqual(
            self.client.delete(f"/api/posts/{post_id}", headers=t_b).status_code, 404
        )

    def test_restart_persistence_through_api(self) -> None:
        self._signup("alice", "pass1", "Alice")
        self._signup("bob", "pass2", "Bob")
        t_a = self._auth_header(self._login("alice", "pass1"))
        t_b = self._auth_header(self._login("bob", "pass2"))

        self.client.post("/api/requests/send", headers=t_a, json={"to": "bob"})
        self.client.post("/api/requests/accept", headers=t_b, json={"from": "alice"})
        self.client.post("/api/posts", headers=t_b, json={"text": "Persisted post"})

        # Recreate Flask app against the same SQLite DB
        restarted_app = create_app(db_path=self.db_path)
        client2 = restarted_app.test_client()

        login_res = client2.post("/api/login", json={"username": "alice", "password": "pass1"})
        self.assertEqual(login_res.status_code, 200)
        hdr2 = self._auth_header(login_res.get_json()["token"])

        feed_res = client2.get("/api/feed", headers=hdr2)
        self.assertEqual(feed_res.status_code, 200)
        self.assertEqual([p["text"] for p in feed_res.get_json()["feed"]], ["Persisted post"])

    def test_ui_pages_and_static_assets_serve_200(self) -> None:
        for path in [
            "/",
            "/login",
            "/feed",
            "/network",
            "/requests",
            "/suggestions",
            "/profile",
            "/profile/alice",
            "/static/styles.css",
            "/static/app.js",
        ]:
            with self.client.get(path) as res:
                self.assertEqual(res.status_code, 200, f"Expected 200 for {path}")


if __name__ == "__main__":
    unittest.main()
