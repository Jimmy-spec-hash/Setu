"""SQLite persistence layer (storage ONLY — no graph, search, or feed logic).

All tables store flat records. On startup, ``load_all`` reads every table into
the in-memory core structures (UserStore, Trie, AuthManager, Graph,
RequestsQueue, FeedManager). Every state mutation persists immediately via the
save/delete helpers below.
"""

import json
import sqlite3
from pathlib import Path

from core.auth import AuthManager
from core.events import EventManager
from core.feed import FeedManager
from core.graph import Graph
from core.requests_queue import RequestsQueue
from core.user_store import UserStore


class SQLiteStorage:
    """Thin SQLite persistence wrapper providing save/delete and load functions."""

    def __init__(self, db_path: str | Path) -> None:
        """Bind storage to a SQLite database file and ensure tables exist."""
        self.db_path = str(db_path)
        self.init_db()

    def _connect(self) -> sqlite3.Connection:
        """Open a SQLite connection with row access by column name."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def init_db(self) -> None:
        """Create required persistence tables if they do not already exist."""
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    username TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    programme TEXT NOT NULL,
                    year INTEGER NOT NULL,
                    bio TEXT NOT NULL,
                    skills TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS passwords (
                    username TEXT PRIMARY KEY,
                    password_hash BLOB NOT NULL,
                    salt BLOB NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS connections (
                    user_a TEXT NOT NULL,
                    user_b TEXT NOT NULL,
                    PRIMARY KEY (user_a, user_b)
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS pending_requests (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    sender TEXT NOT NULL,
                    receiver TEXT NOT NULL,
                    UNIQUE (sender, receiver)
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS posts (
                    id INTEGER PRIMARY KEY,
                    author TEXT NOT NULL,
                    text TEXT NOT NULL,
                    timestamp REAL NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY,
                    title TEXT NOT NULL,
                    type TEXT NOT NULL,
                    description TEXT NOT NULL,
                    date TEXT NOT NULL,
                    start_time TEXT NOT NULL,
                    end_time TEXT NOT NULL,
                    venue TEXT NOT NULL,
                    organiser TEXT NOT NULL,
                    created_at REAL NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS event_attendees (
                    event_id INTEGER NOT NULL,
                    username TEXT NOT NULL,
                    PRIMARY KEY (event_id, username)
                )
                """
            )

    # ------------------------------------------------------------------
    # Save / Delete functions (called after in-memory mutations)
    # ------------------------------------------------------------------

    def save_user(self, profile: dict) -> None:
        """Insert or update a user profile row."""
        skills_json = json.dumps(profile.get("skills", []))
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO users (username, name, programme, year, bio, skills)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    profile["username"],
                    profile["name"],
                    profile["programme"],
                    profile["year"],
                    profile["bio"],
                    skills_json,
                ),
            )

    def delete_user(self, username: str) -> None:
        """Delete a user's persisted profile, password, edges, requests, and posts."""
        with self._connect() as conn:
            conn.execute("DELETE FROM users WHERE username = ?", (username,))
            conn.execute("DELETE FROM passwords WHERE username = ?", (username,))
            conn.execute(
                "DELETE FROM connections WHERE user_a = ? OR user_b = ?",
                (username, username),
            )
            conn.execute(
                "DELETE FROM pending_requests WHERE sender = ? OR receiver = ?",
                (username, username),
            )
            conn.execute("DELETE FROM posts WHERE author = ?", (username,))

    def save_password(self, username: str, password_hash: bytes, salt: bytes) -> None:
        """Persist a user's salted password hash (never plain text)."""
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO passwords (username, password_hash, salt)
                VALUES (?, ?, ?)
                """,
                (username, password_hash, salt),
            )

    def save_connection(self, user_a: str, user_b: str) -> None:
        """Persist an undirected connection in canonical sorted order."""
        u, v = sorted((user_a, user_b))
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO connections (user_a, user_b)
                VALUES (?, ?)
                """,
                (u, v),
            )

    def delete_connection(self, user_a: str, user_b: str) -> None:
        """Remove an undirected connection row."""
        u, v = sorted((user_a, user_b))
        with self._connect() as conn:
            conn.execute(
                "DELETE FROM connections WHERE user_a = ? AND user_b = ?",
                (u, v),
            )

    def save_pending_request(self, sender: str, receiver: str) -> None:
        """Persist a directed pending connection request."""
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO pending_requests (sender, receiver)
                VALUES (?, ?)
                """,
                (sender, receiver),
            )

    def delete_pending_request(self, sender: str, receiver: str) -> None:
        """Remove a pending connection request row (on accept, reject, or cancel)."""
        with self._connect() as conn:
            conn.execute(
                "DELETE FROM pending_requests WHERE sender = ? AND receiver = ?",
                (sender, receiver),
            )

    def save_post(self, post: dict) -> None:
        """Persist a post row."""
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO posts (id, author, text, timestamp)
                VALUES (?, ?, ?, ?)
                """,
                (post["id"], post["author"], post["text"], post["timestamp"]),
            )

    def delete_post(self, post_id: int) -> None:
        """Delete a post row by its ID."""
        with self._connect() as conn:
            conn.execute("DELETE FROM posts WHERE id = ?", (post_id,))

    def save_event(self, event: dict) -> None:
        """Persist an event row."""
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO events (
                    id, title, type, description, date, start_time, end_time,
                    venue, organiser, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    event["id"],
                    event["title"],
                    event["type"],
                    event["description"],
                    event["date"],
                    event["start_time"],
                    event["end_time"],
                    event["venue"],
                    event["organiser"],
                    event["created_at"],
                ),
            )

    def delete_event(self, event_id: int) -> None:
        """Delete an event row and its persisted attendee rows."""
        with self._connect() as conn:
            conn.execute("DELETE FROM events WHERE id = ?", (event_id,))
            conn.execute("DELETE FROM event_attendees WHERE event_id = ?", (event_id,))

    def save_event_attendee(self, event_id: int, username: str) -> None:
        """Persist an event registration row."""
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO event_attendees (event_id, username)
                VALUES (?, ?)
                """,
                (event_id, username),
            )

    def delete_event_attendee(self, event_id: int, username: str) -> None:
        """Delete an event registration row."""
        with self._connect() as conn:
            conn.execute(
                "DELETE FROM event_attendees WHERE event_id = ? AND username = ?",
                (event_id, username),
            )

    # ------------------------------------------------------------------
    # Load functions (called once at application startup)
    # ------------------------------------------------------------------

    def load_users(self) -> list[dict]:
        """Load all user profile dicts from SQLite."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT username, name, programme, year, bio, skills FROM users"
            ).fetchall()
        return [
            {
                "username": row["username"],
                "name": row["name"],
                "programme": row["programme"],
                "year": row["year"],
                "bio": row["bio"],
                "skills": json.loads(row["skills"]),
            }
            for row in rows
        ]

    def load_passwords(self) -> list[tuple[str, bytes, bytes]]:
        """Load all (username, salt, password_hash) rows from SQLite."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT username, salt, password_hash FROM passwords"
            ).fetchall()
        return [
            (row["username"], bytes(row["salt"]), bytes(row["password_hash"]))
            for row in rows
        ]

    def load_connections(self) -> list[tuple[str, str]]:
        """Load all undirected connection pairs from SQLite."""
        with self._connect() as conn:
            rows = conn.execute("SELECT user_a, user_b FROM connections").fetchall()
        return [(row["user_a"], row["user_b"]) for row in rows]

    def load_pending_requests(self) -> list[tuple[str, str]]:
        """Load all pending (sender, receiver) requests in insertion order."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT sender, receiver FROM pending_requests ORDER BY id ASC"
            ).fetchall()
        return [(row["sender"], row["receiver"]) for row in rows]

    def load_posts(self) -> list[dict]:
        """Load all post dicts from SQLite."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, author, text, timestamp FROM posts"
            ).fetchall()
        return [
            {
                "id": row["id"],
                "author": row["author"],
                "text": row["text"],
                "timestamp": row["timestamp"],
            }
            for row in rows
        ]

    def load_events(self) -> list[dict]:
        """Load all event dicts from SQLite."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, title, type, description, date, start_time, end_time,
                       venue, organiser, created_at
                FROM events
                """
            ).fetchall()
        return [
            {
                "id": row["id"],
                "title": row["title"],
                "type": row["type"],
                "description": row["description"],
                "date": row["date"],
                "start_time": row["start_time"],
                "end_time": row["end_time"],
                "venue": row["venue"],
                "organiser": row["organiser"],
                "created_at": row["created_at"],
            }
            for row in rows
        ]

    def load_event_attendees(self) -> list[tuple[int, str]]:
        """Load all (event_id, username) registration pairs from SQLite."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT event_id, username FROM event_attendees"
            ).fetchall()
        return [(row["event_id"], row["username"]) for row in rows]

    def load_all(
        self,
        user_store: UserStore,
        auth: AuthManager,
        graph: Graph,
        requests_queue: RequestsQueue,
        feed: FeedManager,
        events: EventManager | None = None,
    ) -> None:
        """Hydrate all in-memory core structures from SQLite on startup."""
        # 1. Load users into UserStore (which automatically populates Trie) and Graph.
        for user in self.load_users():
            user_store.add_user(
                username=user["username"],
                name=user["name"],
                programme=user["programme"],
                year=user["year"],
                bio=user["bio"],
                skills=user["skills"],
            )
            graph.add_user(user["username"])

        # 2. Load salted password hashes into AuthManager.
        for username, salt, password_hash in self.load_passwords():
            auth.load_credentials(username, salt, password_hash)

        # 3. Load accepted undirected connections into Graph.
        for user_a, user_b in self.load_connections():
            graph.add_user(user_a)
            graph.add_user(user_b)
            graph.add_edge(user_a, user_b)

        # 4. Load pending directed requests in FIFO order into RequestsQueue.
        for sender, receiver in self.load_pending_requests():
            requests_queue.send_request(sender, receiver)

        # 5. Load posts into FeedManager preserving IDs and newest-first order.
        for post in self.load_posts():
            feed.load_post(
                post_id=post["id"],
                author=post["author"],
                text=post["text"],
                timestamp=post["timestamp"],
            )

        # 6. Load events and event attendees if EventManager is provided.
        if events is not None:
            for ev in self.load_events():
                events.load_event(
                    event_id=ev["id"],
                    title=ev["title"],
                    event_type=ev["type"],
                    description=ev["description"],
                    date=ev["date"],
                    start_time=ev["start_time"],
                    end_time=ev["end_time"],
                    venue=ev["venue"],
                    organiser=ev["organiser"],
                    created_at=ev["created_at"],
                )
            for event_id, username in self.load_event_attendees():
                events.load_registration(username, event_id)
