# Setu — Bridge to your campus network

A LinkedIn/Instagram-style networking application for university students, built in Python 3 for a Data Structures and Algorithms course.

## Design Rules & Architecture

- **Pure In-Memory DSA Engine (`core/`):** Every graph traversal, suggestion ranking, prefix search, request queue, feed merge, notification queue, and undo operation runs in Python on custom/built-in in-memory structures (`collections.deque` and `heapq` only; no `networkx`, no external trie/heap libraries).
- **Storage-Only SQLite (`storage/db.py`):** SQLite stores flat rows (`users`, `passwords`, `connections`, `pending_requests`, `posts`). On startup, `SQLiteStorage.load_all(...)` hydrates all in-memory structures; after mutations, save/delete helpers persist state immediately. Zero SQL graph or search queries.
- **Strict Separation:** Flask (`api/app.py`) and the responsive HTML/CSS/vanilla JS UI (`ui/`) act solely as an interface layer calling `core/` functions.

## Project Structure

```text
project/
├── README.md
├── seed_demo.py               # Seeds 30 demo students, connections, requests, posts
├── core/
│   ├── graph.py               # Adjacency-list Graph, BFS degree/path, Jaccard heap suggestions, communities
│   ├── trie.py                # Custom Trie for username & name-word prefix autocomplete
│   ├── user_store.py          # Hash-table (dict) user lookup synced with Trie
│   ├── auth.py                # PBKDF2-HMAC-SHA256 password hashing + dict session tokens
│   ├── requests_queue.py      # Directed pending requests (deque incoming + set outgoing)
│   ├── feed.py                # Newest-first posts, k-way merge feed, likes set, CommentNode tree, trending max-heap
│   ├── notifications.py       # Per-user FIFO notification queues (deque)
│   └── undo.py                # Per-user LIFO undo stack (list)
├── storage/
│   └── db.py                  # SQLite persistence layer (load/save only)
├── api/
│   └── app.py                 # Flask REST API + UI page routes
├── ui/
│   ├── templates/             # Jinja HTML pages (login, feed, profile, network, requests, suggestions)
│   └── static/                # styles.css (dark indigo-cyan theme), setu-icon-A.svg, favicon-A-64.png, and app.js
└── tests/                     # Unit & API integration tests (unittest)
```

## Setup & Run Steps

1. **Create and activate a virtual environment (recommended):**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

2. **Install Flask:**
   ```powershell
   pip install flask
   ```

3. **Run the full test suite:**
   ```powershell
   python -m unittest discover -s project/tests -v
   ```

4. **Seed demo data (30 students, realistic clusters, requests, and posts):**
   ```powershell
   python project/seed_demo.py
   ```
   - All seeded accounts use password: `password123` (example username: `aarav_s`, `ananya_r`, `rohan_k`).

5. **Start the Flask server:**
   ```powershell
   python project/api/app.py
   ```
   Open `http://127.0.0.1:5000` in your browser.

---

## Feature → Data Structure & Complexity Mapping

| Feature | Module | Data Structure / Algorithm | Time Complexity | Why This Structure |
| :--- | :--- | :--- | :--- | :--- |
| Accepted connections graph | `core/graph.py` | Adjacency list (`dict[str, set[str]]`) | `O(1)` avg edge add/remove/check; `O(V + E)` space | Sparse graph; `set` gives `O(1)` membership, no duplicates, and fast set intersection. |
| Degree of connection (1st/2nd/3rd) | `core/graph.py` | BFS (`collections.deque`) bounded at depth 3 | `O(V + E)` worst case (3-hop cap) | Unweighted shortest hop distance; stops early past depth 3. |
| Shortest connection path (`A → B → C`) | `core/graph.py` | BFS (`collections.deque`) + `parent` dict | `O(V + E)` | Guarantees minimum-edge path in an unweighted graph. |
| Mutual connections | `core/graph.py` | Set intersection (`N(a) & N(b)`) | `O(min(deg(a), deg(b)))` avg | Iterates smaller neighbour set with `O(1)` hash lookups in the larger set. |
| "People You May Know" suggestions | `core/graph.py` | 2-hop scan + Jaccard score + `heapq.nlargest` | `O(sum_{v in N(u)} deg(v) + C log k)` | Avoids `O(C log C)` full sort when extracting top `k`; Jaccard normalizes hubs. |
| Campus communities | `core/graph.py` | Connected components via BFS (`deque`) | `O(V + E + V log V)` | Finds all reachable student clusters without recursion stack overflow. |
| Pending connection requests | `core/requests_queue.py` | `dict[str, deque]` (incoming) + `dict[str, set]` (outgoing) | `O(1)` avg send; `O(R)` accept/reject/cancel | `deque` preserves FIFO arrival order; `set` checks duplicates & reverse requests in `O(1)`. |
| User profile lookup | `core/user_store.py` | Hash table (`dict[str, dict]`) | `O(1)` avg lookup/insert/update | Direct access by `username` without linear table scans. |
| Live prefix search | `core/trie.py` | Custom Trie (`TrieNode` with `dict` children + `set` items) | `O(P + M)` query; `O(L)` insert/delete | Query time depends on prefix length `P` and matched subtree `M`, not total users `U`. |
| Authentication & sessions | `core/auth.py` | PBKDF2-HMAC-SHA256 + `dict[str, tuple]` + `dict[str, str]` | `O(1)` avg session lookup + `O(I)` hash | Per-user `os.urandom` salt defeats rainbow tables; `hmac.compare_digest` prevents timing leaks. |
| User posts & Home Feed | `core/feed.py` | Newest-first `list[dict]` per user + `heapq` k-way merge | `O(k + n log k)` / `O(n log k)` | Merges `k` pre-sorted connection lists without sorting all `N` network posts. |
| Post likes | `core/feed.py` | `dict[int, set[str]]` | `O(1)` avg like/unlike/count | Automatic deduplication ensures one like per user per post. |
| Nested comments / replies | `core/feed.py` | `CommentNode` tree + `dict[int, CommentNode]` index | `O(1)` avg reply insert; `O(C)` DFS serialize | Tree models arbitrary reply depth; hash index avoids tree search on reply. |
| Trending posts | `core/feed.py` | Age-decayed score + `heapq` max-heap (negated score) | `O(M + limit log M)` | `heapify` in `O(M)` and pops only top `limit` posts. |
| Per-user notifications | `core/notifications.py` | `dict[str, deque[dict]]` | `O(1)` push and `popleft` | FIFO arrival queue with `O(1)` head removal (unlike `list.pop(0)`). |
| Undo last action | `core/undo.py` | Per-user LIFO stack (`dict[str, list[dict]]`) | `O(1)` amortized push/pop | Reverses the most recent action first (LIFO) in `O(1)`. |
