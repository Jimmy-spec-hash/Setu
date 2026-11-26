"""Demo data seed script for Setu.

Populates SQLite strictly through core/ and storage/db.py (no raw SQL inserts)
so passwords are PBKDF2-hashed with random per-user salts and every in-memory
invariant holds.

Usage:
    python seed.py          # safe to re-run; skips existing users/edges/posts
    python seed.py --reset  # clears the database and reseeds from scratch
"""

import argparse
from datetime import datetime, timedelta
from pathlib import Path
import sys
import time

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.auth import AuthManager
from core.events import EventManager
from core.feed import FeedManager
from core.graph import Graph
from core.requests_queue import RequestsQueue
from core.user_store import UserStore
from storage.db import SQLiteStorage

DEMO_PASSWORD = "setu1234"
DEFAULT_DB_PATH = PROJECT_ROOT / "storage" / "campus.db"

# 30 users: demo + 29 Indian university students across 5 programmes & 3 clusters
DEMO_USERS = [
    ("demo", "Demo Student", "B.Tech CSE", 2, "Exploring campus projects, graphs, and hackathons.", ["Python", "DSA", "React", "Flask"]),
    # Cluster A: B.Tech CSE & B.Tech AI & ML
    ("aarav_s", "Aarav Sharma", "B.Tech CSE", 3, "Building distributed systems and developer tools.", ["Python", "DSA", "Flask", "Linux"]),
    ("riya_k", "Riya Kulkarni", "B.Tech CSE", 2, "Campus shuttle tracker builder and UI tinkerer.", ["React", "Python", "UI/UX", "DSA"]),
    ("arjun_m", "Arjun Mehta", "B.Tech AI & ML", 3, "Training lightweight vision models for edge devices.", ["Python", "ML", "PyTorch", "DSA"]),
    ("kabir_r", "Kabir Rao", "B.Tech CSE", 4, "Search engines, tries, and backend scalability.", ["Python", "DSA", "Go", "Cybersecurity"]),
    ("ananya_p", "Ananya Patel", "B.Tech AI & ML", 3, "NLP research intern and open-source contributor.", ["Python", "ML", "NLP", "React"]),
    ("sneha_v", "Sneha Verma", "B.Tech CSE", 2, "Competitive programmer and ACM chapter volunteer.", ["C++", "DSA", "Python", "Cybersecurity"]),
    ("rohan_d", "Rohan Deshmukh", "B.Tech AI & ML", 3, "Recommender systems and graph analytics.", ["Python", "ML", "SQL", "DSA"]),
    ("tanya_g", "Tanya Gupta", "B.Tech CSE", 1, "First-year builder learning web dev and Python.", ["Python", "HTML", "React", "UI/UX"]),
    ("meera_n", "Meera Nair", "B.Tech CSE", 4, "Applied cryptography and network security.", ["Cybersecurity", "Python", "Linux", "DSA"]),
    ("vikram_b", "Vikram Bhat", "B.Tech AI & ML", 2, "Computer vision and Kaggle competitions.", ["Python", "ML", "OpenCV", "Flutter"]),
    ("ishita_c", "Ishita Chatterjee", "B.Tech CSE", 2, "Cross-platform mobile apps for student clubs.", ["Flutter", "React", "UI/UX", "Python"]),
    ("dev_i", "Dev Iyer", "B.Tech CSE", 3, "Compilers, parsers, and systems programming.", ["C", "Python", "DSA", "Linux"]),
    # Cluster B: B.Tech ECE
    ("aditya_k", "Aditya Kumar", "B.Tech ECE", 3, "Smart-campus IoT sensor nodes and telemetry.", ["IoT", "Embedded C", "Python", "DSA"]),
    ("pooja_w", "Pooja Wagh", "B.Tech ECE", 2, "Robotics club firmware lead and PCB designer.", ["Embedded C", "IoT", "Python", "ROS"]),
    ("manish_u", "Manish Upadhyay", "B.Tech ECE", 4, "Autonomous drones and real-time control loops.", ["Embedded C", "C++", "IoT", "ML"]),
    ("karthik_l", "Karthik Lakshman", "B.Tech ECE", 3, "Hardware security and FPGA prototyping.", ["Embedded C", "Cybersecurity", "Verilog", "Python"]),
    ("siddharth_j", "Siddharth Joshi", "B.Tech ECE", 2, "Edge AI on microcontrollers and TinyML.", ["IoT", "ML", "Embedded C", "Python"]),
    ("nisha_a", "Nisha Agarwal", "B.Tech ECE", 4, "Signal processing and wireless sensor meshes.", ["Python", "IoT", "ML", "Embedded C"]),
    ("neha_s", "Neha Sinha", "B.Tech ECE", 1, "Exploring Arduino projects and C programming.", ["Embedded C", "IoT", "Python"]),
    ("rahul_y", "Rahul Yadav", "B.Tech ECE", 3, "EV battery telemetry and CAN bus dashboards.", ["IoT", "Embedded C", "React", "Python"]),
    ("kavya_h", "Kavya Hegde", "B.Tech ECE", 4, "Placement coordinator and embedded systems TA.", ["Embedded C", "DSA", "IoT", "Cybersecurity"]),
    # Cluster C: BBA & B.Des
    ("varun_f", "Varun Fernandes", "BBA", 3, "Campus startup incubator and product strategy.", ["UI/UX", "Product", "React", "Analytics"]),
    ("sakshi_m", "Sakshi Mishra", "B.Des", 2, "Design systems, typography, and interaction design.", ["UI/UX", "Figma", "React", "Flutter"]),
    ("diya_p", "Diya Pillai", "BBA", 2, "Tech entrepreneurship and campus hackathon organizer.", ["Product", "Analytics", "UI/UX", "Python"]),
    ("pranav_r", "Pranav Reddy", "B.Des", 4, "3D interfaces and design tooling for engineers.", ["UI/UX", "Figma", "React", "Flutter"]),
    ("nikhil_z", "Nikhil Zaveri", "BBA", 3, "Fintech case competitions and growth analytics.", ["Analytics", "Python", "Product", "SQL"]),
    ("shreya_o", "Shreya Oberoi", "B.Des", 1, "First-year UX researcher and visual storyteller.", ["UI/UX", "Figma", "Flutter"]),
    ("omkar_k", "Omkar Kale", "BBA", 4, "Venture research and early-stage SaaS metrics.", ["Product", "Analytics", "SQL", "UI/UX"]),
    ("kriti_x", "Kriti Saxena", "B.Des", 3, "Prototyping mobile apps and accessibility audits.", ["UI/UX", "Flutter", "React", "Figma"]),
]

# 60 undirected connections across 3 programme clusters + bridges:
# - demo has 5 direct (1st-degree) friends: aarav_s, riya_k, arjun_m, aditya_k, varun_f
# - kabir_r (3 mutuals), sneha_v (2 mutuals), rohan_d (2 mutuals), pooja_w (2 mutuals) are 2nd degree
# - ananya_p is exactly 3rd degree from demo (e.g. demo -> riya_k -> kabir_r -> ananya_p)
DEMO_CONNECTIONS = [
    # Demo's 5 direct connections (1st degree)
    ("demo", "aarav_s"),
    ("demo", "riya_k"),
    ("demo", "arjun_m"),
    ("demo", "aditya_k"),
    ("demo", "varun_f"),
    # Cluster A (CSE & AI & ML)
    ("aarav_s", "riya_k"),
    ("riya_k", "arjun_m"),
    ("aarav_s", "arjun_m"),
    ("aarav_s", "kabir_r"),
    ("riya_k", "kabir_r"),
    ("arjun_m", "kabir_r"),
    ("aarav_s", "sneha_v"),
    ("riya_k", "sneha_v"),
    ("sneha_v", "kabir_r"),
    ("riya_k", "rohan_d"),
    ("arjun_m", "rohan_d"),
    ("rohan_d", "kabir_r"),
    ("aarav_s", "tanya_g"),
    ("tanya_g", "sneha_v"),
    ("kabir_r", "ananya_p"),
    ("sneha_v", "ananya_p"),
    ("ananya_p", "meera_n"),
    ("ananya_p", "vikram_b"),
    ("kabir_r", "meera_n"),
    ("meera_n", "vikram_b"),
    ("meera_n", "ishita_c"),
    ("rohan_d", "vikram_b"),
    ("vikram_b", "dev_i"),
    ("sneha_v", "ishita_c"),
    ("ishita_c", "dev_i"),
    ("tanya_g", "dev_i"),
    # Cluster B (ECE) + bridges to A & C
    ("aditya_k", "pooja_w"),
    ("aditya_k", "manish_u"),
    ("aditya_k", "karthik_l"),
    ("pooja_w", "varun_f"),
    ("pooja_w", "manish_u"),
    ("pooja_w", "siddharth_j"),
    ("pooja_w", "rohan_d"),
    ("manish_u", "karthik_l"),
    ("manish_u", "rahul_y"),
    ("karthik_l", "nisha_a"),
    ("karthik_l", "neha_s"),
    ("siddharth_j", "nisha_a"),
    ("siddharth_j", "rahul_y"),
    ("siddharth_j", "kavya_h"),
    ("nisha_a", "neha_s"),
    ("nisha_a", "rahul_y"),
    ("neha_s", "kavya_h"),
    ("rahul_y", "kavya_h"),
    # Cluster C (BBA & B.Des) + bridge to B
    ("varun_f", "sakshi_m"),
    ("varun_f", "diya_p"),
    ("varun_f", "pranav_r"),
    ("sakshi_m", "diya_p"),
    ("sakshi_m", "shreya_o"),
    ("sakshi_m", "nikhil_z"),
    ("diya_p", "pranav_r"),
    ("pranav_r", "omkar_k"),
    ("nikhil_z", "shreya_o"),
    ("shreya_o", "omkar_k"),
    ("omkar_k", "kriti_x"),
]

# 3 incoming requests TO demo + 2 outgoing requests FROM demo
DEMO_PENDING_REQUESTS = [
    ("meera_n", "demo"),
    ("karthik_l", "demo"),
    ("nikhil_z", "demo"),
    ("demo", "ishita_c"),
    ("demo", "nisha_a"),
]

# 40 posts spread across the last 14 days (in hours ago)
DEMO_POSTS = [
    ("riya_k", "Built a BFS-based campus map in Python to find shortest walking routes between labs.", 2),
    ("demo", "Just joined Setu! Looking to collaborate on graph algorithms and React UI projects.", 4),
    ("aarav_s", "Benchmarked our k-way merge feed with heapq — O(n log k) feels super snappy.", 7),
    ("arjun_m", "Anyone want to team up for the hackathon this weekend? Need a Flutter or UI/UX partner.", 11),
    ("aditya_k", "Deployed 8 low-power IoT air-quality nodes across the ECE courtyard.", 16),
    ("varun_f", "Hosting an open pitch night for student builders this Friday at 6 PM.", 22),
    ("kabir_r", "Trying out a trie for autocomplete — prefix queries stay O(P) no matter how many users join.", 29),
    ("demo", "Exploring 2nd-degree suggestions with Jaccard similarity. Mutual friends make a huge difference!", 35),
    ("sneha_v", "Solved 5 classic BFS/DFS graph problems today — happy to review solutions with juniors.", 42),
    ("pooja_w", "Finished soldering our custom sensor shield for the robotics rover.", 50),
    ("sakshi_m", "Put together a dark-mode component kit in Figma for campus hackathons.", 58),
    ("rohan_d", "Why Jaccard similarity avoids letting high-degree hubs dominate friend suggestions.", 66),
    ("ananya_p", "Fine-tuning a small transformer model on campus Q&A threads.", 74),
    ("manish_u", "PID flight controller stabilized cleanly during our outdoor quadcopter test!", 83),
    ("aarav_s", "Reminder: keep your core DSA engine separate from Flask routes so everything is unit-testable.", 92),
    ("riya_k", "Added animated shortest-path chains to our project showcase slides.", 101),
    ("diya_p", "Registrations for the Chanakya Build Sprint close Thursday night — form your teams!", 110),
    ("karthik_l", "Testing a lightweight AES-GCM packet wrapper for our embedded telemetry link.", 119),
    ("arjun_m", "Converted our PyTorch classifier to ONNX and cut inference latency by 3x.", 128),
    ("meera_n", "Never store plain-text passwords: PBKDF2-HMAC-SHA256 + random per-user salt every time.", 137),
    ("vikram_b", "Training an attendance-free smart lab occupancy counter with OpenCV.", 146),
    ("ishita_c", "Shipping a Flutter timetable widget with offline SQLite caching.", 155),
    ("dev_i", "Wrote a tiny bytecode VM in C over the weekend — stack frames finally clicked!", 164),
    ("tanya_g", "First week building with Python dicts and sets instead of nested loops. Huge speedup!", 173),
    ("siddharth_j", "Running TinyML gesture recognition directly on an ESP32 board.", 182),
    ("nisha_a", "Comparing mesh routing protocols for multi-building campus IoT networks.", 191),
    ("neha_s", "Built my first blinking LED state machine in Embedded C today!", 200),
    ("rahul_y", "Streaming live battery pack voltage from our Formula Student prototype to a React dashboard.", 209),
    ("kavya_h", "Mock DSA interviews start next Monday — brush up on trees, heaps, and BFS.", 218),
    ("pranav_r", "Prototyping an interactive 3D campus tour map with clean keyboard navigation.", 227),
    ("nikhil_z", "Analyzing campus cafeteria wait times with simple queueing theory models.", 236),
    ("shreya_o", "Running 10 quick user interviews with first-years to simplify onboarding flows.", 245),
    ("omkar_k", "Putting together a starter guide for student teams pitching to campus incubators.", 254),
    ("kriti_x", "Audited contrast ratios and focus rings across 4 student web apps today.", 263),
    ("varun_f", "Looking for 2 backend engineers to help scale our student book-exchange MVP.", 272),
    ("aditya_k", "Calibrated our LoRa gateway antenna — getting 1.4 km range across campus.", 281),
    ("aarav_s", "Why sets beat lists for adjacency-list membership checks: O(1) average vs O(deg).", 290),
    ("arjun_m", "Sharing our starter notebook for visualising graph embeddings in Python.", 300),
    ("riya_k", "Anyone else prepping for systems & DSA viva this week? Drop your hardest questions!", 312),
    ("kabir_r", "Using collections.deque for O(1) FIFO queues instead of list.pop(0).", 324),
]

# 10 upcoming events over the next 30 days (days_ahead, start_time, end_time, type, title, venue, desc, organiser, attendees)
DEMO_EVENTS = [
    (
        2, "10:00", "18:00", "Hackathon",
        "Chanakya Build Sprint 2026",
        "Innovation Atrium, Block B",
        "8-hour campus hackathon focused on student utilities and graph visualisers.",
        "aarav_s",
        ["aarav_s", "riya_k", "arjun_m", "kabir_r", "sneha_v"],
    ),
    (
        2, "11:00", "13:00", "Workshop",
        "Graphs & Tries Hands-On Lab",
        "CS Seminar Hall 204",
        "Build BFS shortest-path visualisers and prefix autocomplete trees in Python.",
        "kabir_r",
        ["kabir_r", "riya_k", "varun_f", "demo"],
    ),
    (
        5, "15:00", "17:30", "Competition",
        "ACM Campus CodeClash #4",
        "Programming Lab 1",
        "Timed ICPC-style contest featuring trees, heaps, and shortest-path puzzles.",
        "sneha_v",
        ["sneha_v", "aarav_s", "arjun_m", "rohan_d"],
    ),
    (
        7, "14:00", "16:00", "Seminar",
        "Graph Neural Networks in Practice",
        "Auditorium C1",
        "Faculty & senior research talk on link prediction and recommender systems.",
        "ananya_p",
        ["ananya_p", "arjun_m", "rohan_d", "aditya_k"],
    ),
    (
        10, "23:59", "23:59", "Deadline",
        "Smart Campus Pitch Deck Submission",
        "Online Portal / Incubator Desk",
        "Submit your 5-slide MVP deck for the semester startup grant.",
        "varun_f",
        ["varun_f", "riya_k", "diya_p", "sakshi_m"],
    ),
    (
        12, "16:00", "18:00", "Club Event",
        "Robotics & IoT Rover Demo Night",
        "ECE Courtyard",
        "Live autonomous rover runs and telemetry dashboard showcase.",
        "aditya_k",
        ["aditya_k", "pooja_w", "manish_u", "varun_f"],
    ),
    (
        15, "10:30", "13:30", "Workshop",
        "Dark-Mode UI & Accessibility Clinic",
        "Design Studio 102",
        "Hands-on critique covering typography, focus rings, and responsive grids.",
        "sakshi_m",
        ["sakshi_m", "riya_k", "tanya_g", "kriti_x"],
    ),
    (
        19, "09:30", "17:00", "Competition",
        "FinTech & Analytics Case Challenge",
        "Management Wing Hall A",
        "24-hour product & analytics case competition open to all programmes.",
        "nikhil_z",
        ["nikhil_z", "varun_f", "omkar_k", "diya_p"],
    ),
    (
        23, "09:00", "21:00", "Hackathon",
        "AI & Edge IoT Campus Hack",
        "Central Makerspace",
        "Build TinyML and sensor-mesh prototypes with hardware kits provided.",
        "pooja_w",
        ["pooja_w", "aditya_k", "arjun_m", "siddharth_j"],
    ),
    (
        27, "17:00", "18:30", "Club Event",
        "Open-Source & Systems Demo Day",
        "LHC-101",
        "Lightning talks from student builders shipping projects this semester.",
        "aarav_s",
        ["aarav_s", "riya_k", "dev_i", "kabir_r"],
    ),
]


def seed_database(db_path: Path = DEFAULT_DB_PATH, reset: bool = False) -> dict:
    """Seed users, connections, pending requests, posts, and events via core/ + SQLiteStorage."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if reset and db_path.exists():
        db_path.unlink()

    storage = SQLiteStorage(db_path)
    auth = AuthManager()
    user_store = UserStore()
    graph = Graph()
    requests_queue = RequestsQueue(graph)
    feed = FeedManager(graph)
    events = EventManager(graph)

    # Hydrate existing DB state first so re-running without --reset is idempotent.
    storage.load_all(user_store, auth, graph, requests_queue, feed, events=events)

    for username, name, programme, year, bio, skills in DEMO_USERS:
        if user_store.exists(username) or auth.user_exists(username):
            continue
        ok, msg = auth.signup(username, DEMO_PASSWORD)
        if not ok:
            raise RuntimeError(f"Signup failed for {username}: {msg}")

        creds = auth.get_credentials(username)
        storage.save_password(username, creds[1], creds[0])

        user_store.add_user(
            username=username,
            name=name,
            programme=programme,
            year=year,
            bio=bio,
            skills=skills,
        )
        storage.save_user(user_store.get_user(username))
        graph.add_user(username)

    for sender, receiver in DEMO_CONNECTIONS:
        if graph.are_connected(sender, receiver):
            continue
        ok_req, _ = requests_queue.send_request(sender, receiver)
        if not ok_req:
            continue
        ok_acc, _ = requests_queue.accept(receiver, sender)
        if ok_acc:
            storage.save_connection(sender, receiver)

    for sender, receiver in DEMO_PENDING_REQUESTS:
        ok_req, _ = requests_queue.send_request(sender, receiver)
        if ok_req:
            storage.save_pending_request(sender, receiver)

    existing_post_keys = {
        (p["author"], p["text"]) for p in storage.load_posts()
    }
    now = time.time()
    for author, text, hours_ago in DEMO_POSTS:
        if (author, text) in existing_post_keys:
            continue
        post = feed.create_post(author, text, timestamp=now - hours_ago * 3600.0)
        storage.save_post(post)
        existing_post_keys.add((author, text))

    existing_events = {
        (ev["title"], ev["organiser"]): ev for ev in storage.load_events()
    }
    today = datetime.now().date()
    for days_ahead, start_t, end_t, ev_type, title, venue, desc, organiser, reg_users in DEMO_EVENTS:
        key = (title, organiser)
        if key in existing_events:
            ev = existing_events[key]
        else:
            ev_date = (today + timedelta(days=days_ahead)).strftime("%Y-%m-%d")
            ev = events.create_event(
                title=title,
                event_type=ev_type,
                description=desc,
                date=ev_date,
                start_time=start_t,
                end_time=end_t,
                venue=venue,
                organiser=organiser,
            )
            storage.save_event(ev)
            existing_events[key] = ev

        for attendee in reg_users:
            ok_reg, _, _ = events.register(attendee, ev["id"])
            if ok_reg:
                storage.save_event_attendee(ev["id"], attendee)

    summary = {
        "users": len(storage.load_users()),
        "connections": len(storage.load_connections()),
        "pending_requests": len(storage.load_pending_requests()),
        "posts": len(storage.load_posts()),
        "events": len(storage.load_events()),
    }
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed Setu demo database.")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Clear existing SQLite database and reseed from scratch.",
    )
    args = parser.parse_args()

    summary = seed_database(reset=args.reset)
    print(
        f"Seeded summary -> users: {summary['users']}, "
        f"connections: {summary['connections']}, "
        f"pending requests: {summary['pending_requests']}, "
        f"posts: {summary['posts']}, "
        f"events: {summary['events']}"
    )
    print(f"Login with username: demo  password: {DEMO_PASSWORD}")


if __name__ == "__main__":
    main()
