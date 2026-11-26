"""Demo data seed script for Setu (Bridge to your campus network).

Creates 30 realistic university student profiles, accepted connections across
campus clusters, pending connection requests, and timestamped posts using ONLY
core/ and storage/db.py (never bypassing core logic with raw SQL).

Usage:
    python project/seed_demo.py
"""

from pathlib import Path
import sys
import time

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.auth import AuthManager
from core.feed import FeedManager
from core.graph import Graph
from core.requests_queue import RequestsQueue
from core.user_store import UserStore
from storage.db import SQLiteStorage


DEMO_PASSWORD = "password123"

DEMO_USERS = [
    ("aarav_s", "Aarav Sharma", "B.Tech CSE", 3, "Building distributed systems and campus tools.", ["Python", "Flask", "Systems", "DSA"]),
    ("ananya_r", "Ananya Rao", "B.Tech CSE", 3, "Competitive programmer & ACM club lead.", ["C++", "Graphs", "Python", "Algorithms"]),
    ("rohan_k", "Rohan Kulkarni", "B.Tech AI & DS", 3, "Working on NLP and graph neural networks.", ["Python", "PyTorch", "ML"]),
    ("priya_m", "Priya Menon", "B.Tech CSE", 2, "Frontend & accessibility enthusiast.", ["JavaScript", "CSS", "React", "UI"]),
    ("vikram_d", "Vikram Desai", "B.Tech ECE", 4, "Embedded Linux and robotics club captain.", ["C", "Embedded", "ROS", "Python"]),
    ("sneha_p", "Sneha Patel", "B.Tech IT", 2, "Open-source contributor & Linux tinkerer.", ["Linux", "Go", "Docker", "SQL"]),
    ("kabir_n", "Kabir Nair", "B.Tech CSE", 4, "Interned on backend search infrastructure.", ["Java", "Tries", "Search", "Python"]),
    ("meera_v", "Meera Verma", "B.Sc CS", 2, "Interested in cryptography and security.", ["Python", "Security", "Math"]),
    ("arjun_t", "Arjun Tiwari", "B.Tech CSE", 1, "Freshman exploring web dev and hackathons.", ["HTML", "CSS", "Python"]),
    ("divya_b", "Divya Bhat", "B.Tech AI & DS", 3, "Data visualization and student analytics.", ["Python", "Pandas", "SQL"]),
    ("aditya_g", "Aditya Gupta", "B.Tech ECE", 3, "VLSI & FPGA digital design researcher.", ["Verilog", "C++", "Hardware"]),
    ("ishita_c", "Ishita Chatterjee", "B.Tech CSE", 2, "Mobile apps and campus community builder.", ["Flutter", "Dart", "Firebase"]),
    ("karthik_l", "Karthik Lakshman", "B.Tech IT", 4, "Cloud architecture and DevOps automation.", ["AWS", "Terraform", "Python"]),
    ("nisha_a", "Nisha Agarwal", "M.Tech Data Science", 1, "Graph mining & recommender systems research.", ["Python", "Recommender", "ML"]),
    ("siddharth_j", "Siddharth Joshi", "B.Tech CSE", 3, "Game dev and real-time physics engines.", ["C++", "OpenGL", "Rust"]),
    ("pooja_w", "Pooja Wagh", "B.Tech ECE", 2, "IoT sensor networks for smart campus.", ["Arduino", "MQTT", "Python"]),
    ("rahul_y", "Rahul Yadav", "B.Tech Mechanical", 3, "CAD simulation and EV powertrain team.", ["CAD", "MATLAB", "Python"]),
    ("kavya_h", "Kavya Hegde", "B.Tech CSE", 4, "Placement coordinator & algorithms TA.", ["DSA", "Java", "System Design"]),
    ("nikhil_z", "Nikhil Zaveri", "B.Tech AI & DS", 2, "Computer vision & edge inference.", ["OpenCV", "PyTorch", "C++"]),
    ("tanya_q", "Tanya Qureshi", "B.Sc CS", 3, "Product design and user research.", ["Figma", "UX", "JavaScript"]),
    ("varun_f", "Varun Fernandes", "B.Tech IT", 1, "Learning C, Python, and Git workflows.", ["C", "Python", "Git"]),
    ("riya_e", "Riya Eapen", "B.Tech CSE", 2, "Debate society & tech blogging.", ["Writing", "Python", "Flask"]),
    ("manish_u", "Manish Upadhyay", "B.Tech ECE", 4, "Autonomous drones & control theory.", ["ROS", "Control", "C++"]),
    ("shreya_o", "Shreya Oberoi", "M.Tech Data Science", 2, "Time-series forecasting & finance.", ["Python", "Stats", "SQL"]),
    ("dev_i", "Dev Iyer", "B.Tech CSE", 3, "Compilers and programming languages.", ["Rust", "LLVM", "C"]),
    ("kriti_x", "Kriti Saxena", "B.Tech AI & DS", 1, "First-year AI club member.", ["Python", "NumPy"]),
    ("pranav_p", "Pranav Pillai", "B.Tech Mechanical", 2, "Formula Student aerodynamics & telemetry.", ["Python", "Telemetry", "CFD"]),
    ("neha_s", "Neha Sinha", "B.Tech IT", 3, "Full-stack engineering & databases.", ["Python", "PostgreSQL", "React"]),
    ("omkar_k", "Omkar Kale", "B.Tech CSE", 4, "Distributed consensus and Raft.", ["Go", "Distributed", "Systems"]),
    ("sakshi_m", "Sakshi Mishra", "B.Sc CS", 1, "Exploring competitive programming.", ["C++", "DSA"]),
]

# Undirected accepted connections across 3 natural campus clusters + bridges
DEMO_CONNECTIONS = [
    # Cluster 1: CSE / AI Builders (densely connected around aarav_s, ananya_r, rohan_k)
    ("aarav_s", "ananya_r"),
    ("aarav_s", "rohan_k"),
    ("aarav_s", "priya_m"),
    ("aarav_s", "kabir_n"),
    ("ananya_r", "rohan_k"),
    ("ananya_r", "kavya_h"),
    ("ananya_r", "meera_v"),
    ("ananya_r", "sakshi_m"),
    ("rohan_k", "nisha_a"),
    ("rohan_k", "divya_b"),
    ("rohan_k", "nikhil_z"),
    ("priya_m", "ishita_c"),
    ("priya_m", "tanya_q"),
    ("priya_m", "riya_e"),
    ("kabir_n", "omkar_k"),
    ("kabir_n", "dev_i"),
    ("kabir_n", "kavya_h"),
    ("kavya_h", "neha_s"),
    ("sneha_p", "karthik_l"),
    ("sneha_p", "neha_s"),
    ("sneha_p", "aarav_s"),
    ("meera_v", "arjun_t"),
    ("arjun_t", "varun_f"),
    ("divya_b", "shreya_o"),
    ("nisha_a", "kriti_x"),
    ("siddharth_j", "dev_i"),
    ("siddharth_j", "ananya_r"),
    # Cluster 2: Hardware / Robotics / Mechanical
    ("vikram_d", "aditya_g"),
    ("vikram_d", "pooja_w"),
    ("vikram_d", "manish_u"),
    ("aditya_g", "pooja_w"),
    ("manish_u", "rahul_y"),
    ("rahul_y", "pranav_p"),
    ("pooja_w", "nikhil_z"),  # Bridge between Cluster 1 and Cluster 2
    # Isolated small pair (separate community for BFS community demo)
    ("karthik_l", "omkar_k"),
]

DEMO_PENDING_REQUESTS = [
    ("kavya_h", "aarav_s"),   # incoming to aarav_s (shares ananya_r, kabir_n)
    ("nisha_a", "aarav_s"),   # incoming to aarav_s
    ("aarav_s", "omkar_k"),   # outgoing from aarav_s
    ("arjun_t", "priya_m"),
    ("kriti_x", "rohan_k"),
    ("pranav_p", "vikram_d"),
]

DEMO_POSTS = [
    ("ananya_r", "Hosting a Graph Theory & BFS/DFS workshop tomorrow at 5 PM in LHC-201!", 45),
    ("rohan_k", "Just benchmarked our campus recommender with Jaccard similarity — huge precision boost.", 90),
    ("priya_m", "Redesigned the Setu profile cards for mobile screens. Feedback welcome!", 130),
    ("kabir_n", "Why Tries beat SQL LIKE queries for real-time prefix autocomplete.", 180),
    ("sneha_p", "Linux install fest this Saturday! Bring your laptops to the CS lab.", 240),
    ("kavya_h", "DSA viva tip: always explain WHY you picked a set vs list or heap vs full sort.", 300),
    ("vikram_d", "Our autonomous rover cleared the outdoor obstacle course on the first run!", 360),
    ("nisha_a", "Reading classic papers on link prediction in sparse social networks.", 420),
    ("omkar_k", "Implemented a toy Raft leader election simulator in Go over the weekend.", 480),
    ("aarav_s", "Built an in-memory k-way merge home feed using Python heapq in O(n log k).", 520),
    ("divya_b", "Visualizing campus club overlap using connected components.", 600),
    ("ishita_c", "Looking for 2 teammates for next weekend's Smart Campus hackathon!", 660),
    ("meera_v", "Why PBKDF2-HMAC-SHA256 + per-user random salt + hmac.compare_digest matters.", 720),
    ("pooja_w", "Deployed 6 new temperature & air-quality nodes across the hostel blocks.", 780),
    ("dev_i", "Writing a recursive-descent parser and AST evaluator from scratch.", 840),
    ("neha_s", "SQLite is awesome for lightweight persistence when paired with clean separation.", 900),
    ("riya_e", "Published notes from yesterday's Systems & Society seminar.", 960),
    ("manish_u", "PID tuning for quadcopters is equal parts math and patience.", 1020),
    ("rahul_y", "EV battery pack thermal simulation passed steady-state checks!", 1080),
    ("shreya_o", "Comparing exponential time-decay functions for trending feeds.", 1140),
]


def seed_database(db_path: Path | None = None) -> Path:
    """Reset and seed the SQLite database through core/ and storage/db.py."""
    target_db = db_path or (PROJECT_ROOT / "storage" / "campus.db")
    target_db.parent.mkdir(parents=True, exist_ok=True)
    if target_db.exists():
        target_db.unlink()

    storage = SQLiteStorage(target_db)
    auth = AuthManager()
    user_store = UserStore()
    graph = Graph()
    requests_queue = RequestsQueue(graph)
    feed = FeedManager(graph)

    for username, name, programme, year, bio, skills in DEMO_USERS:
        ok, msg = auth.signup(username, DEMO_PASSWORD)
        if not ok:
            raise RuntimeError(f"Failed signup for {username}: {msg}")
        creds = auth.get_credentials(username)
        storage.save_password(username, creds[1], creds[0])

        user_store.add_user(username, name, programme, year, bio, skills)
        storage.save_user(user_store.get_user(username))
        graph.add_user(username)

    for u, v in DEMO_CONNECTIONS:
        if graph.add_edge(u, v):
            storage.save_connection(u, v)

    for sender, receiver in DEMO_PENDING_REQUESTS:
        ok, _ = requests_queue.send_request(sender, receiver)
        if ok:
            storage.save_pending_request(sender, receiver)

    now = time.time()
    for author, text, minutes_ago in DEMO_POSTS:
        post = feed.create_post(author, text, timestamp=now - minutes_ago * 60)
        storage.save_post(post)

    print(
        f"Seeded {len(DEMO_USERS)} users, {len(DEMO_CONNECTIONS)} connections, "
        f"{len(DEMO_PENDING_REQUESTS)} pending requests, and {len(DEMO_POSTS)} posts "
        f"into {target_db}"
    )
    print(f"Demo login example -> username: aarav_s | password: {DEMO_PASSWORD}")
    return target_db


if __name__ == "__main__":
    seed_database()
