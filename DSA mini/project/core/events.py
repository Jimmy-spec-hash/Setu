"""In-memory campus Events & Competitions engine.

Data structures used (zero SQL or external libraries):
- ``_events`` (dict[int, dict]): hash table mapping event_id -> event for O(1)
  average lookup, delete checks, and lazy deletion validation.
- ``_upcoming_heap`` (list[tuple[str, str, int]]): min-heap keyed by
  (date, start_time, event_id) so upcoming_events pops soonest events first and
  lazily discards cancelled or past events without O(E) heap rebuilds on delete.
- ``_by_date`` (dict[str, list[dict]]): maps "YYYY-MM-DD" -> sorted list of
  that day's events for O(1) per-day lookup in calendar_month(year, month).
- ``_attendees`` (dict[int, set[str]]): maps event_id -> set of registered
  usernames for O(1) average duplicate checks and O(min(deg, A)) friends_going
  set intersection with Graph.neighbours(user).
- ``_user_events`` (dict[str, set[int]]): maps username -> set of registered
  event IDs so time-clash checks inspect only that user's events.
- ``_by_type`` (dict[str, set[int]]): inverted index mapping event type -> set
  of event IDs for fast search_events_by_type queries.
"""

import calendar
from datetime import datetime
import heapq
import time

from core.graph import Graph


class EventManager:
    """Manages campus events, calendar grouping, registrations, and clash warnings."""

    VALID_TYPES = (
        "Hackathon",
        "Competition",
        "Workshop",
        "Seminar",
        "Club Event",
        "Deadline",
    )

    def __init__(self, graph: Graph) -> None:
        """Initialize empty event indexes bound to the existing social Graph.

        Time Complexity: O(1)
        """
        self._graph = graph
        self._events: dict[int, dict] = {}
        self._upcoming_heap: list[tuple[str, str, int]] = []
        self._by_date: dict[str, list[dict]] = {}
        self._attendees: dict[int, set[str]] = {}
        self._user_events: dict[str, set[int]] = {}
        self._by_type: dict[str, set[int]] = {}
        self._next_id: int = 1

    @staticmethod
    def _validate_date(date_str: str) -> str:
        clean = date_str.strip()
        datetime.strptime(clean, "%Y-%m-%d")
        return clean

    @staticmethod
    def _validate_time(time_str: str) -> str:
        clean = time_str.strip()
        datetime.strptime(clean, "%H:%M")
        return clean

    @staticmethod
    def _is_past(event: dict, now: datetime) -> bool:
        """Return True if an event's end date/time is strictly before ``now``."""
        today_str = now.strftime("%Y-%m-%d")
        now_time_str = now.strftime("%H:%M")
        if event["date"] < today_str:
            return True
        if event["date"] == today_str and event["end_time"] < now_time_str:
            return True
        return False

    @staticmethod
    def _times_overlap(e1: dict, e2: dict) -> bool:
        """Return True if two same-date events have overlapping [start, end] times."""
        s1, end1 = e1["start_time"], e1["end_time"]
        s2, end2 = e2["start_time"], e2["end_time"]
        if s1 == end1 and s2 == end2:
            return s1 == s2
        if s1 == end1:
            return s2 <= s1 < end2
        if s2 == end2:
            return s1 <= s2 < end1
        return s1 < end2 and s2 < end1

    def _insert_event(self, event: dict) -> dict:
        """Register an event across all in-memory indexes."""
        eid = event["id"]
        self._events[eid] = event
        self._attendees[eid] = set()
        self._by_type.setdefault(event["type"], set()).add(eid)

        day_list = self._by_date.setdefault(event["date"], [])
        day_list.append(event)
        day_list.sort(key=lambda item: (item["start_time"], item["id"]))

        heapq.heappush(self._upcoming_heap, (event["date"], event["start_time"], eid))
        return dict(event)

    def create_event(
        self,
        title: str,
        event_type: str,
        description: str,
        date: str,
        start_time: str,
        end_time: str,
        venue: str,
        organiser: str,
        created_at: float | None = None,
    ) -> dict:
        """Create and index a new event or competition.

        Raises ValueError if required fields, date, time, or type are invalid.

        Time Complexity: O(log E + D log D) where E is total events and D is
            events on that specific date.
        """
        clean_title = title.strip()
        clean_type = event_type.strip()
        clean_desc = description.strip()
        clean_venue = venue.strip()
        clean_organiser = organiser.strip()

        if not clean_title:
            raise ValueError("Event title cannot be empty.")
        if clean_type not in self.VALID_TYPES:
            raise ValueError(
                f"Invalid event type '{clean_type}'. Must be one of: {', '.join(self.VALID_TYPES)}."
            )
        if not clean_venue:
            raise ValueError("Venue cannot be empty.")
        if not clean_organiser:
            raise ValueError("Organiser cannot be empty.")

        clean_date = self._validate_date(date)
        clean_start = self._validate_time(start_time)
        clean_end = self._validate_time(end_time)
        if clean_end < clean_start:
            raise ValueError("End time cannot be earlier than start time.")

        event = {
            "id": self._next_id,
            "title": clean_title,
            "type": clean_type,
            "description": clean_desc,
            "date": clean_date,
            "start_time": clean_start,
            "end_time": clean_end,
            "venue": clean_venue,
            "organiser": clean_organiser,
            "created_at": time.time() if created_at is None else float(created_at),
        }
        self._next_id += 1
        return self._insert_event(event)

    def load_event(
        self,
        event_id: int,
        title: str,
        event_type: str,
        description: str,
        date: str,
        start_time: str,
        end_time: str,
        venue: str,
        organiser: str,
        created_at: float,
    ) -> dict:
        """Load a persisted event from SQLite preserving its original ID.

        Time Complexity: O(log E + D log D)
        """
        eid = int(event_id)
        if eid >= self._next_id:
            self._next_id = eid + 1

        event = {
            "id": eid,
            "title": title,
            "type": event_type,
            "description": description,
            "date": date,
            "start_time": start_time,
            "end_time": end_time,
            "venue": venue,
            "organiser": organiser,
            "created_at": float(created_at),
        }
        return self._insert_event(event)

    def get_event(self, event_id: int) -> dict | None:
        """Look up an event by ID in O(1) average time.

        Time Complexity: O(1) average
        """
        event = self._events.get(event_id)
        return dict(event) if event is not None else None

    def delete_event(self, event_id: int, username: str) -> tuple[bool, str]:
        """Delete an event only if ``username`` is its organiser.

        Uses lazy deletion for ``_upcoming_heap``: removes the event from
        ``_events`` immediately in O(1) so future ``upcoming_events`` calls skip
        the stale heap entry without scanning the heap.

        Time Complexity: O(D + A) where D is events on that date and A is attendees
        """
        event = self._events.get(event_id)
        if event is None:
            return False, "Event not found."
        if event["organiser"] != username:
            return False, "Only the organiser can delete this event."

        del self._events[event_id]

        # Remove from date bucket
        day_list = self._by_date.get(event["date"], [])
        self._by_date[event["date"]] = [e for e in day_list if e["id"] != event_id]
        if not self._by_date[event["date"]]:
            del self._by_date[event["date"]]

        # Remove from type index
        type_set = self._by_type.get(event["type"])
        if type_set is not None:
            type_set.discard(event_id)
            if not type_set:
                del self._by_type[event["type"]]

        # Remove attendee reverse mappings
        attendee_set = self._attendees.pop(event_id, set())
        for attendee in attendee_set:
            u_events = self._user_events.get(attendee)
            if u_events is not None:
                u_events.discard(event_id)
                if not u_events:
                    del self._user_events[attendee]

        return True, f"Deleted event '{event['title']}'."

    def upcoming_events(
        self,
        limit: int = 20,
        event_type: str | None = None,
        now: datetime | None = None,
    ) -> list[dict]:
        """Return up to ``limit`` upcoming events ordered soonest-first via min-heap.

        Lazily discards cancelled events (missing from ``_events``) and past
        events as they are popped from the heap, pushing non-expired entries back
        after reading.

        Time Complexity: O((k + P) log E) where k is items examined before
            collecting ``limit`` results and P is lazily discarded past/deleted entries.
        """
        if limit <= 0:
            return []

        if event_type is not None and event_type not in self.VALID_TYPES:
            raise ValueError(f"Invalid event type '{event_type}'.")

        current_dt = datetime.now() if now is None else now
        results: list[dict] = []
        reinsert: list[tuple[str, str, int]] = []
        seen_ids: set[int] = set()

        while self._upcoming_heap and len(results) < limit:
            date_str, start_str, eid = heapq.heappop(self._upcoming_heap)
            event = self._events.get(eid)
            if event is None or eid in seen_ids:
                # Lazy deletion: cancelled event or duplicate heap entry -> discard
                continue
            if self._is_past(event, current_dt):
                # Lazy deletion: past event -> permanently discard from heap
                continue

            seen_ids.add(eid)
            reinsert.append((date_str, start_str, eid))
            if event_type is None or event["type"] == event_type:
                results.append(dict(event))

        for entry in reinsert:
            heapq.heappush(self._upcoming_heap, entry)

        return results

    def calendar_month(self, year: int, month: int) -> dict[str, list[dict]]:
        """Return events grouped by date ('YYYY-MM-DD' -> list) for the given month.

        Time Complexity: O(D_m + K_m) where D_m <= 31 days in month and K_m is
            events in that month.
        """
        _, num_days = calendar.monthrange(year, month)
        grouped: dict[str, list[dict]] = {}
        for day in range(1, num_days + 1):
            date_key = f"{year:04d}-{month:02d}-{day:02d}"
            day_events = self._by_date.get(date_key)
            if day_events:
                grouped[date_key] = [dict(e) for e in day_events]
        return grouped

    def search_events_by_type(
        self,
        event_type: str,
        include_past: bool = False,
        now: datetime | None = None,
    ) -> list[dict]:
        """Return events of ``event_type`` sorted chronologically via type index.

        Time Complexity: O(T log T) where T is the number of events of that type
        """
        if event_type not in self.VALID_TYPES:
            raise ValueError(f"Invalid event type '{event_type}'.")

        current_dt = datetime.now() if now is None else now
        matching: list[dict] = []
        for eid in self._by_type.get(event_type, ()):
            event = self._events.get(eid)
            if event is None:
                continue
            if not include_past and self._is_past(event, current_dt):
                continue
            matching.append(dict(event))

        matching.sort(key=lambda e: (e["date"], e["start_time"], e["id"]))
        return matching

    def register(self, user: str, event_id: int) -> tuple[bool, str, list[str]]:
        """Register ``user`` for ``event_id`` and return any time-clash warnings.

        Duplicate registrations are rejected, while overlapping same-date events
        produce a clear warning without blocking registration.

        Time Complexity: O(U_e) where U_e is the number of events ``user`` is
            already registered for.
        """
        target = self._events.get(event_id)
        if target is None:
            return False, "Event not found.", []

        attendee_set = self._attendees[event_id]
        if user in attendee_set:
            return False, "You are already registered for this event.", []

        warnings: list[str] = []
        for other_id in self._user_events.get(user, ()):
            other = self._events.get(other_id)
            if other is None:
                continue
            if other["date"] == target["date"] and self._times_overlap(target, other):
                warnings.append(
                    f"Time clash with '{other['title']}' ({other['start_time']}–{other['end_time']})."
                )

        attendee_set.add(user)
        self._user_events.setdefault(user, set()).add(event_id)
        return True, f"Registered for '{target['title']}'.", warnings

    def load_registration(self, user: str, event_id: int) -> bool:
        """Restore a persisted registration from storage on startup.

        Time Complexity: O(1) average
        """
        if event_id not in self._events:
            return False
        self._attendees[event_id].add(user)
        self._user_events.setdefault(user, set()).add(event_id)
        return True

    def unregister(self, user: str, event_id: int) -> tuple[bool, str]:
        """Remove ``user``'s registration from ``event_id``.

        Time Complexity: O(1) average
        """
        if event_id not in self._events:
            return False, "Event not found."
        attendee_set = self._attendees[event_id]
        if user not in attendee_set:
            return False, "You are not registered for this event."

        attendee_set.remove(user)
        u_events = self._user_events.get(user)
        if u_events is not None:
            u_events.discard(event_id)
            if not u_events:
                del self._user_events[user]

        return True, "Unregistered from event."

    def attendees(self, event_id: int) -> set[str]:
        """Return a copy of the set of registered usernames for ``event_id``.

        Time Complexity: O(A) where A is the number of attendees
        """
        return set(self._attendees.get(event_id, ()))

    def friends_going(self, user: str, event_id: int) -> set[str]:
        """Return accepted connections of ``user`` who are registered for ``event_id``.

        Reuses ``Graph.neighbours(user)`` intersected with the attendee set so no
        graph logic is duplicated.

        Time Complexity: O(min(deg(user), A)) average
        """
        attendee_set = self._attendees.get(event_id)
        if not attendee_set:
            return set()
        return self._graph.neighbours(user) & attendee_set
