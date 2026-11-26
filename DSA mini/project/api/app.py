"""Flask REST API layer for the university student networking app.

This layer handles HTTP parsing, token authentication, input validation, and
persistence triggers ONLY. All data-structure operations (graph traversals,
Jaccard suggestions, Trie prefix search, request queues, auth hashing, and
k-way feed merging) live in ``core/``.
"""

from datetime import datetime
from functools import wraps
from pathlib import Path
import sys

from flask import Flask, g, jsonify, render_template, request

# Ensure project/ is on sys.path when running api/app.py directly.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.auth import AuthManager
from core.events import EventManager
from core.feed import FeedManager
from core.graph import Graph
from core.requests_queue import RequestsQueue
from core.user_store import UserStore
from storage.db import SQLiteStorage


def _parse_positive_int(raw: str | None, default: int) -> int | None:
    """Parse a positive integer query parameter, returning None if invalid."""
    if raw is None or raw == "":
        return default
    try:
        value = int(raw)
    except ValueError:
        return None
    if value <= 0:
        return None
    return value


def create_app(db_path: str | Path | None = None) -> Flask:
    """Create and configure the Flask app, hydrating core structures from SQLite."""
    app = Flask(
        __name__,
        template_folder=str(PROJECT_ROOT / "ui" / "templates"),
        static_folder=str(PROJECT_ROOT / "ui" / "static"),
    )

    resolved_db = (
        Path(db_path) if db_path is not None else PROJECT_ROOT / "storage" / "campus.db"
    )
    resolved_db.parent.mkdir(parents=True, exist_ok=True)

    storage = SQLiteStorage(resolved_db)
    user_store = UserStore()
    auth = AuthManager()
    graph = Graph()
    requests_queue = RequestsQueue(graph)
    feed = FeedManager(graph)
    events = EventManager(graph)

    # Hydrate all in-memory DSA structures from SQLite on startup.
    storage.load_all(user_store, auth, graph, requests_queue, feed, events=events)

    def require_auth(fn):
        """Decorator enforcing Bearer token authentication via AuthManager."""

        @wraps(fn)
        def wrapper(*args, **kwargs):
            header = request.headers.get("Authorization", "")
            if not header.startswith("Bearer "):
                return jsonify({"error": "Authorization Bearer token required."}), 401
            token = header[len("Bearer ") :].strip()
            username = auth.get_username(token)
            if username is None:
                return jsonify({"error": "Invalid or expired session token."}), 401
            g.current_user = username
            g.token = token
            return fn(*args, **kwargs)

        return wrapper

    def _json_body() -> dict | None:
        data = request.get_json(silent=True)
        return data if isinstance(data, dict) else None

    # ------------------------------------------------------------------
    # Authentication endpoints
    # ------------------------------------------------------------------

    @app.post("/api/signup")
    def signup():
        data = _json_body()
        if data is None:
            return jsonify({"error": "JSON request body is required."}), 400

        username = str(data.get("username", "")).strip()
        password = data.get("password", "")
        name = str(data.get("name", "")).strip()
        programme = str(data.get("programme", "")).strip()
        year = data.get("year", 1)
        if year is None or isinstance(year, bool) or not isinstance(year, (int, str)):
            return jsonify({"error": "year must be an integer or string."}), 400
        bio = str(data.get("bio", "")).strip()
        skills = data.get("skills", [])

        if not username or not isinstance(password, str) or not password or not name:
            return (
                jsonify({"error": "username, password, and name are required."}),
                400,
            )
        if not isinstance(skills, list) or not all(isinstance(s, str) for s in skills):
            return jsonify({"error": "skills must be a list of strings."}), 400

        ok, msg = auth.signup(username, password)
        if not ok:
            status = 409 if "taken" in msg.lower() else 400
            return jsonify({"error": msg}), status

        user_store.add_user(
            username=username,
            name=name,
            programme=programme,
            year=year,
            bio=bio,
            skills=skills,
        )
        graph.add_user(username)

        creds = auth.get_credentials(username)
        if creds is not None:
            storage.save_password(username, creds[1], creds[0])
        profile = user_store.get_user(username)
        if profile is not None:
            storage.save_user(profile)

        return jsonify({"message": msg, "user": profile}), 201

    @app.post("/api/login")
    def login():
        data = _json_body()
        if data is None:
            return jsonify({"error": "JSON request body is required."}), 400

        username = str(data.get("username", "")).strip()
        password = data.get("password", "")
        if not username or not isinstance(password, str) or not password:
            return jsonify({"error": "username and password are required."}), 400

        token = auth.login(username, password)
        if token is None:
            return jsonify({"error": "Invalid username or password."}), 401

        return jsonify({"token": token, "username": username}), 200

    @app.post("/api/logout")
    @require_auth
    def logout():
        auth.logout(g.token)
        return jsonify({"message": "Logged out successfully."}), 200

    # ------------------------------------------------------------------
    # Profile & Search endpoints
    # ------------------------------------------------------------------

    @app.get("/api/profile")
    @app.get("/api/profile/<username>")
    @require_auth
    def get_profile(username: str | None = None):
        target = g.current_user if username is None else username.strip()
        profile = user_store.get_user(target)
        if profile is None:
            return jsonify({"error": f"User '{target}' not found."}), 404
        return jsonify({"user": profile}), 200

    @app.put("/api/profile")
    @require_auth
    def update_profile():
        data = _json_body()
        if data is None:
            return jsonify({"error": "JSON request body is required."}), 400

        skills = data.get("skills")
        if skills is not None and (
            not isinstance(skills, list) or not all(isinstance(s, str) for s in skills)
        ):
            return jsonify({"error": "skills must be a list of strings."}), 400

        name = data.get("name")
        if name is not None and not str(name).strip():
            return jsonify({"error": "name cannot be empty."}), 400

        if "year" in data and (
            data["year"] is None
            or isinstance(data["year"], bool)
            or not isinstance(data["year"], (int, str))
        ):
            return jsonify({"error": "year must be an integer or string."}), 400

        updated = user_store.update_profile(
            username=g.current_user,
            name=str(name) if name is not None else None,
            programme=str(data["programme"]) if "programme" in data else None,
            year=data["year"] if "year" in data else None,
            bio=str(data["bio"]) if "bio" in data else None,
            skills=skills,
        )
        if not updated:
            return jsonify({"error": "User not found."}), 404

        profile = user_store.get_user(g.current_user)
        if profile is not None:
            storage.save_user(profile)
        return jsonify({"user": profile}), 200

    @app.get("/api/search")
    @require_auth
    def search_users():
        prefix = request.args.get("prefix", "").strip()
        limit = _parse_positive_int(request.args.get("limit"), default=10)
        if not prefix:
            return jsonify({"error": "Query parameter 'prefix' is required."}), 400
        if limit is None:
            return jsonify({"error": "Query parameter 'limit' must be positive."}), 400

        matches = user_store.search_prefix(prefix, limit=limit)
        return jsonify({"results": matches}), 200

    # ------------------------------------------------------------------
    # Connection Requests & Graph endpoints
    # ------------------------------------------------------------------

    @app.get("/api/requests")
    @require_auth
    def list_requests():
        return (
            jsonify(
                {
                    "incoming": requests_queue.list_incoming(g.current_user),
                    "outgoing": requests_queue.list_outgoing(g.current_user),
                }
            ),
            200,
        )

    @app.post("/api/requests/send")
    @require_auth
    def send_request():
        data = _json_body()
        if data is None:
            return jsonify({"error": "JSON request body is required."}), 400
        receiver = str(data.get("to") or data.get("username") or "").strip()
        if not receiver:
            return jsonify({"error": "Target username ('to') is required."}), 400
        if not user_store.exists(receiver):
            return jsonify({"error": f"User '{receiver}' not found."}), 404

        ok, msg = requests_queue.send_request(g.current_user, receiver)
        if not ok:
            return jsonify({"error": msg}), 400

        storage.save_pending_request(g.current_user, receiver)
        return jsonify({"message": msg}), 201

    @app.post("/api/requests/accept")
    @require_auth
    def accept_request():
        data = _json_body()
        if data is None:
            return jsonify({"error": "JSON request body is required."}), 400
        sender = str(data.get("from") or data.get("username") or "").strip()
        if not sender:
            return jsonify({"error": "Sender username ('from') is required."}), 400

        ok, msg = requests_queue.accept(g.current_user, sender)
        if not ok:
            return jsonify({"error": msg}), 400

        storage.save_connection(g.current_user, sender)
        storage.delete_pending_request(sender, g.current_user)
        return jsonify({"message": msg}), 200

    @app.post("/api/requests/reject")
    @require_auth
    def reject_request():
        data = _json_body()
        if data is None:
            return jsonify({"error": "JSON request body is required."}), 400
        sender = str(data.get("from") or data.get("username") or "").strip()
        if not sender:
            return jsonify({"error": "Sender username ('from') is required."}), 400

        ok, msg = requests_queue.reject(g.current_user, sender)
        if not ok:
            return jsonify({"error": msg}), 400

        storage.delete_pending_request(sender, g.current_user)
        return jsonify({"message": msg}), 200

    @app.post("/api/requests/cancel")
    @require_auth
    def cancel_request():
        data = _json_body()
        if data is None:
            return jsonify({"error": "JSON request body is required."}), 400
        receiver = str(data.get("to") or data.get("username") or "").strip()
        if not receiver:
            return jsonify({"error": "Target username ('to') is required."}), 400

        ok, msg = requests_queue.cancel(g.current_user, receiver)
        if not ok:
            return jsonify({"error": msg}), 400

        storage.delete_pending_request(g.current_user, receiver)
        return jsonify({"message": msg}), 200

    @app.get("/api/connections")
    @require_auth
    def my_connections():
        usernames = sorted(graph.neighbours(g.current_user))
        profiles = [
            user_store.get_user(u) for u in usernames if user_store.exists(u)
        ]
        return jsonify({"connections": usernames, "profiles": profiles}), 200

    @app.delete("/api/connections/<username>")
    @require_auth
    def remove_connection(username: str):
        target = username.strip()
        if not user_store.exists(target):
            return jsonify({"error": f"User '{target}' not found."}), 404
        if not graph.remove_edge(g.current_user, target):
            return jsonify({"error": f"You are not connected with '{target}'."}), 400

        storage.delete_connection(g.current_user, target)
        return jsonify({"message": f"Removed connection with {target}."}), 200

    @app.get("/api/mutuals/<username>")
    @require_auth
    def mutual_connections(username: str):
        target = username.strip()
        if not user_store.exists(target):
            return jsonify({"error": f"User '{target}' not found."}), 404

        mutuals = sorted(graph.mutual_connections(g.current_user, target))
        return jsonify({"mutuals": mutuals, "count": len(mutuals)}), 200

    @app.get("/api/suggestions")
    @require_auth
    def suggestions():
        k = _parse_positive_int(request.args.get("k"), default=10)
        if k is None:
            return jsonify({"error": "Query parameter 'k' must be positive."}), 400

        items = graph.suggest_people(g.current_user, k=k)
        return jsonify({"suggestions": items}), 200

    @app.get("/api/degree/<username>")
    @require_auth
    def degree_of_connection(username: str):
        target = username.strip()
        if not user_store.exists(target):
            return jsonify({"error": f"User '{target}' not found."}), 404

        deg = graph.degree_of_connection(g.current_user, target)
        return jsonify({"target": target, "degree": deg}), 200

    @app.get("/api/path/<username>")
    @require_auth
    def shortest_path(username: str):
        target = username.strip()
        if not user_store.exists(target):
            return jsonify({"error": f"User '{target}' not found."}), 404

        path = graph.shortest_path(g.current_user, target)
        return jsonify({"target": target, "path": path}), 200

    # ------------------------------------------------------------------
    # Posts & Home Feed endpoints
    # ------------------------------------------------------------------

    @app.post("/api/posts")
    @require_auth
    def create_post():
        data = _json_body()
        if data is None:
            return jsonify({"error": "JSON request body is required."}), 400
        text = str(data.get("text", "")).strip()
        if not text:
            return jsonify({"error": "Post text is required."}), 400

        post = feed.create_post(g.current_user, text)
        storage.save_post(post)
        return jsonify({"post": post}), 201

    @app.delete("/api/posts/<int:post_id>")
    @require_auth
    def delete_post(post_id: int):
        existing = feed.get_post(post_id)
        if existing is None:
            return jsonify({"error": f"Post {post_id} not found."}), 404
        if existing["author"] != g.current_user:
            return jsonify({"error": "You can only delete your own posts."}), 403

        feed.delete_post(post_id, g.current_user)
        storage.delete_post(post_id)
        return jsonify({"message": f"Deleted post {post_id}."}), 200

    @app.get("/api/posts/me")
    @require_auth
    def my_posts():
        limit_raw = request.args.get("limit")
        limit = None
        if limit_raw is not None and limit_raw != "":
            limit = _parse_positive_int(limit_raw, default=20)
            if limit is None:
                return jsonify({"error": "Query parameter 'limit' must be positive."}), 400

        posts = feed.my_posts(g.current_user, limit=limit)
        return jsonify({"posts": posts}), 200

    @app.get("/api/feed")
    @require_auth
    def home_feed():
        limit = _parse_positive_int(request.args.get("limit"), default=20)
        if limit is None:
            return jsonify({"error": "Query parameter 'limit' must be positive."}), 400

        posts = feed.home_feed(g.current_user, limit=limit)
        return jsonify({"feed": posts}), 200

    # ------------------------------------------------------------------
    # Events & Calendar endpoints
    # ------------------------------------------------------------------

    def _enrich_event(ev: dict, viewer: str) -> dict:
        eid = ev["id"]
        att_set = events.attendees(eid)
        friends = sorted(events.friends_going(viewer, eid))
        friend_names = [
            {
                "username": u,
                "name": (user_store.get_user(u) or {}).get("name", u),
            }
            for u in friends
        ]
        enriched = dict(ev)
        enriched["attendee_count"] = len(att_set)
        enriched["friends_going"] = friends
        enriched["friends_going_profiles"] = friend_names
        enriched["is_registered"] = viewer in att_set
        return enriched

    @app.post("/api/events")
    @require_auth
    def create_event():
        data = _json_body()
        if data is None:
            return jsonify({"error": "JSON request body is required."}), 400

        try:
            ev = events.create_event(
                title=str(data.get("title", "")),
                event_type=str(data.get("type", "")),
                description=str(data.get("description", "")),
                date=str(data.get("date", "")),
                start_time=str(data.get("start_time", "")),
                end_time=str(data.get("end_time", "")),
                venue=str(data.get("venue", "")),
                organiser=g.current_user,
            )
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

        storage.save_event(ev)
        return jsonify({"event": _enrich_event(ev, g.current_user)}), 201

    @app.delete("/api/events/<int:event_id>")
    @require_auth
    def delete_event(event_id: int):
        existing = events.get_event(event_id)
        if existing is None:
            return jsonify({"error": f"Event {event_id} not found."}), 404
        ok, msg = events.delete_event(event_id, g.current_user)
        if not ok:
            return jsonify({"error": msg}), 403

        storage.delete_event(event_id)
        return jsonify({"message": msg}), 200

    @app.get("/api/events/upcoming")
    @require_auth
    def list_upcoming_events():
        limit = _parse_positive_int(request.args.get("limit"), default=20)
        if limit is None:
            return jsonify({"error": "Query parameter 'limit' must be positive."}), 400

        event_type = request.args.get("type", "").strip() or None
        try:
            items = events.upcoming_events(limit=limit, event_type=event_type)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

        return (
            jsonify(
                {
                    "events": [_enrich_event(ev, g.current_user) for ev in items],
                    "types": list(EventManager.VALID_TYPES),
                }
            ),
            200,
        )

    @app.get("/api/events/calendar")
    @require_auth
    def calendar_month_events():
        now = datetime.now()
        year = _parse_positive_int(request.args.get("year"), default=now.year)
        month = _parse_positive_int(request.args.get("month"), default=now.month)
        if year is None or month is None or month < 1 or month > 12:
            return jsonify({"error": "Valid year and month (1-12) are required."}), 400

        grouped = events.calendar_month(year, month)
        enriched_days = {
            day: [_enrich_event(ev, g.current_user) for ev in day_events]
            for day, day_events in grouped.items()
        }
        return jsonify({"year": year, "month": month, "days": enriched_days}), 200

    @app.get("/api/events/<int:event_id>")
    @require_auth
    def get_event_details(event_id: int):
        ev = events.get_event(event_id)
        if ev is None:
            return jsonify({"error": f"Event {event_id} not found."}), 404

        enriched = _enrich_event(ev, g.current_user)
        enriched["attendees"] = sorted(events.attendees(event_id))
        return jsonify({"event": enriched}), 200

    @app.post("/api/events/<int:event_id>/register")
    @require_auth
    def register_for_event(event_id: int):
        if events.get_event(event_id) is None:
            return jsonify({"error": f"Event {event_id} not found."}), 404

        ok, msg, warnings = events.register(g.current_user, event_id)
        if not ok:
            return jsonify({"error": msg}), 400

        storage.save_event_attendee(event_id, g.current_user)
        return (
            jsonify(
                {
                    "message": msg,
                    "warnings": warnings,
                    "attendee_count": len(events.attendees(event_id)),
                }
            ),
            200,
        )

    @app.post("/api/events/<int:event_id>/unregister")
    @app.delete("/api/events/<int:event_id>/register")
    @require_auth
    def unregister_from_event(event_id: int):
        if events.get_event(event_id) is None:
            return jsonify({"error": f"Event {event_id} not found."}), 404

        ok, msg = events.unregister(g.current_user, event_id)
        if not ok:
            return jsonify({"error": msg}), 400

        storage.delete_event_attendee(event_id, g.current_user)
        return (
            jsonify(
                {
                    "message": msg,
                    "attendee_count": len(events.attendees(event_id)),
                }
            ),
            200,
        )

    # ------------------------------------------------------------------
    # UI Page Routes (served by Flask templates)
    # ------------------------------------------------------------------

    @app.get("/")
    @app.get("/feed")
    def ui_feed():
        return render_template("feed.html", active_page="feed")

    @app.get("/login")
    def ui_login():
        return render_template("login.html", active_page="login")

    @app.get("/network")
    def ui_network():
        return render_template("network.html", active_page="network")

    @app.get("/requests")
    def ui_requests():
        return render_template("requests.html", active_page="requests")

    @app.get("/suggestions")
    def ui_suggestions():
        return render_template("suggestions.html", active_page="suggestions")

    @app.get("/events")
    def ui_events():
        return render_template("events.html", active_page="events")

    @app.get("/profile")
    @app.get("/profile/<username>")
    def ui_profile(username: str | None = None):
        return render_template(
            "profile.html",
            active_page="profile",
            target_username=username or "",
        )

    return app


if __name__ == "__main__":
    create_app().run(debug=True)
