"""In-memory social feed engine, engagement structures, and trending ranking.

Data structures used:
- ``_posts_by_user`` (dict[str, list[dict]]): each user's posts sorted newest-first.
- ``_post_owner`` (dict[int, str]): O(1) average post_id -> author lookup.
- ``_likes_by_post`` (dict[int, set[str]]): set of liker usernames per post for
  O(1) average duplicate-free like/unlike checks.
- ``CommentNode`` tree + ``_comment_index`` (dict[int, CommentNode]): tree
  representing nested comment/reply threads, paired with a hash map so adding a
  reply to any nested comment takes O(1) average time without tree search.
- ``heapq`` max-heap (via negated keys) for O(n log k) home feed k-way merge
  and O(M + limit log M) age-decayed trending posts.
"""

import heapq
import time

from core.graph import Graph


class CommentNode:
    """Tree node representing a single comment or nested reply on a post.

    Why a tree:
    - Replies form a natural hierarchy (comment -> reply -> nested reply) of
      arbitrary depth. Each node stores a ``children`` list preserving reply
      chronological order, serialized recursively via ``to_dict()``.
    """

    def __init__(
        self,
        comment_id: int,
        post_id: int,
        author: str,
        text: str,
        timestamp: float,
        parent_id: int | None = None,
    ) -> None:
        self.id = comment_id
        self.post_id = post_id
        self.author = author
        self.text = text
        self.timestamp = timestamp
        self.parent_id = parent_id
        self.children: list[CommentNode] = []

    def to_dict(self) -> dict:
        """Serialize this comment node and its subtree of nested replies."""
        return {
            "id": self.id,
            "post_id": self.post_id,
            "author": self.author,
            "text": self.text,
            "timestamp": self.timestamp,
            "parent_id": self.parent_id,
            "replies": [child.to_dict() for child in self.children],
        }


class FeedManager:
    """Manages posts, likes, nested comments, k-way feed merge, and trending posts."""

    def __init__(self, graph: Graph) -> None:
        """Initialize empty post, like, and comment structures bound to Graph.

        Time Complexity: O(1)
        """
        self._graph = graph
        self._posts_by_user: dict[str, list[dict]] = {}
        self._post_owner: dict[int, str] = {}
        self._next_id: int = 1

        # Likes: post_id -> set of usernames (O(1) toggle & automatic deduplication)
        self._likes_by_post: dict[int, set[str]] = {}

        # Nested comment trees: post_id -> list of root CommentNodes
        self._comments_by_post: dict[int, list[CommentNode]] = {}
        # Hash index for O(1) parent lookup when adding a reply at any depth
        self._comment_index: dict[int, CommentNode] = {}
        self._comment_counts: dict[int, int] = {}
        self._next_comment_id: int = 1

    def create_post(
        self,
        author: str,
        text: str,
        timestamp: float | None = None,
    ) -> dict:
        """Create a post and insert it into author's newest-first post list.

        Time Complexity: O(P) worst case where P is author's post count
        """
        clean_author = author.strip()
        clean_text = text.strip()
        if not clean_author:
            raise ValueError("Author cannot be empty.")
        if not clean_text:
            raise ValueError("Post text cannot be empty.")

        ts = time.time() if timestamp is None else float(timestamp)
        post = {
            "id": self._next_id,
            "author": clean_author,
            "text": clean_text,
            "timestamp": ts,
        }
        self._next_id += 1
        self._insert_sorted_post(post)
        return dict(post)

    def _insert_sorted_post(self, post: dict) -> None:
        """Insert a post into its author's list maintaining newest-first order."""
        author = post["author"]
        user_posts = self._posts_by_user.setdefault(author, [])
        idx = 0
        while idx < len(user_posts) and user_posts[idx]["timestamp"] > post["timestamp"]:
            idx += 1
        user_posts.insert(idx, post)
        self._post_owner[post["id"]] = author

    def load_post(
        self,
        post_id: int,
        author: str,
        text: str,
        timestamp: float,
    ) -> dict:
        """Load an existing post from storage into memory preserving its ID.

        Time Complexity: O(P) where P is the author's loaded post count
        """
        clean_author = author.strip()
        post = {
            "id": int(post_id),
            "author": clean_author,
            "text": text,
            "timestamp": float(timestamp),
        }
        if post["id"] >= self._next_id:
            self._next_id = post["id"] + 1

        self._insert_sorted_post(post)
        return dict(post)

    def get_post(self, post_id: int) -> dict | None:
        """Return a single post by ID, or None if it does not exist.

        Time Complexity: O(P) where P is the owner's number of posts
        """
        owner = self._post_owner.get(post_id)
        if owner is None:
            return None
        for post in self._posts_by_user.get(owner, []):
            if post["id"] == post_id:
                return dict(post)
        return None

    def _collect_comment_ids(self, node: CommentNode, out: list[int]) -> None:
        """Collect all comment IDs in a CommentNode subtree via DFS."""
        out.append(node.id)
        for child in node.children:
            self._collect_comment_ids(child, out)

    def _reindex_comment_subtree(self, node: CommentNode) -> None:
        """Re-register a restored CommentNode subtree into ``_comment_index``."""
        self._comment_index[node.id] = node
        if node.id >= self._next_comment_id:
            self._next_comment_id = node.id + 1
        for child in node.children:
            self._reindex_comment_subtree(child)

    def snapshot_post(self, post_id: int) -> dict | None:
        """Capture a post along with its likes and comment tree (for undo).

        Time Complexity: O(P + C) where C is the number of comments on the post
        """
        post = self.get_post(post_id)
        if post is None:
            return None
        return {
            "post": post,
            "likes": set(self._likes_by_post.get(post_id, set())),
            "comment_roots": list(self._comments_by_post.get(post_id, [])),
            "comment_count": self._comment_counts.get(post_id, 0),
        }

    def restore_post(self, snapshot: dict) -> dict:
        """Restore a previously deleted post snapshot (used by UndoManager).

        Time Complexity: O(P + C)
        """
        post = dict(snapshot["post"])
        post_id = post["id"]
        if post_id >= self._next_id:
            self._next_id = post_id + 1
        self._insert_sorted_post(post)

        likes = set(snapshot.get("likes", set()))
        if likes:
            self._likes_by_post[post_id] = likes

        roots: list[CommentNode] = list(snapshot.get("comment_roots", []))
        if roots:
            self._comments_by_post[post_id] = roots
            self._comment_counts[post_id] = snapshot.get("comment_count", 0)
            for root in roots:
                self._reindex_comment_subtree(root)

        return dict(post)

    def delete_post(self, post_id: int, username: str) -> bool:
        """Delete a post (and its likes/comments) only if ``username`` is its owner.

        Time Complexity: O(P + C) where P is owner's posts and C is post's comments
        """
        owner = self._post_owner.get(post_id)
        if owner is None or owner != username:
            return False

        user_posts = self._posts_by_user.get(owner, [])
        for i, post in enumerate(user_posts):
            if post["id"] == post_id:
                user_posts.pop(i)
                del self._post_owner[post_id]
                if not user_posts:
                    del self._posts_by_user[owner]

                self._likes_by_post.pop(post_id, None)
                roots = self._comments_by_post.pop(post_id, [])
                self._comment_counts.pop(post_id, None)
                ids_to_remove: list[int] = []
                for root in roots:
                    self._collect_comment_ids(root, ids_to_remove)
                for cid in ids_to_remove:
                    self._comment_index.pop(cid, None)
                return True

        return False

    def my_posts(self, user: str, limit: int | None = None) -> list[dict]:
        """Return ``user``'s posts in newest-first order (optionally capped).

        Time Complexity: O(min(P, limit))
        """
        if limit is not None and limit <= 0:
            return []

        posts = self._posts_by_user.get(user, [])
        selected = posts if limit is None else posts[:limit]
        return [dict(post) for post in selected]

    def home_feed(self, user: str, limit: int = 20) -> list[dict]:
        """Build user's home feed via k-way merge of connections' newest-first lists.

        Uses a min-heap (``heapq``) storing tuples of:
            (-timestamp, author_index, post_index)

        Time Complexity: O(k + n log k), i.e. O(n log k) for returning n posts
            across k connected authors.
        """
        if limit <= 0:
            return []

        connections = sorted(self._graph.neighbours(user))
        post_lists = [
            self._posts_by_user[conn]
            for conn in connections
            if conn in self._posts_by_user and self._posts_by_user[conn]
        ]
        if not post_lists:
            return []

        heap: list[tuple[float, int, int]] = [
            (-posts[0]["timestamp"], author_idx, 0)
            for author_idx, posts in enumerate(post_lists)
        ]
        heapq.heapify(heap)

        feed: list[dict] = []
        while heap and len(feed) < limit:
            _, author_idx, post_idx = heapq.heappop(heap)
            feed.append(dict(post_lists[author_idx][post_idx]))

            next_idx = post_idx + 1
            if next_idx < len(post_lists[author_idx]):
                next_post = post_lists[author_idx][next_idx]
                heapq.heappush(heap, (-next_post["timestamp"], author_idx, next_idx))

        return feed

    # ------------------------------------------------------------------
    # Likes
    # ------------------------------------------------------------------

    def like_post(self, post_id: int, username: str) -> bool:
        """Add a like from ``username`` to ``post_id``.

        Returns False if the post does not exist or was already liked by user.

        Time Complexity: O(1) average
        """
        if post_id not in self._post_owner:
            return False
        likers = self._likes_by_post.setdefault(post_id, set())
        if username in likers:
            return False
        likers.add(username)
        return True

    def unlike_post(self, post_id: int, username: str) -> bool:
        """Remove a like from ``username`` on ``post_id``.

        Time Complexity: O(1) average
        """
        likers = self._likes_by_post.get(post_id)
        if likers is None or username not in likers:
            return False
        likers.remove(username)
        if not likers:
            del self._likes_by_post[post_id]
        return True

    def like_count(self, post_id: int) -> int:
        """Return the number of unique likes on a post.

        Time Complexity: O(1)
        """
        return len(self._likes_by_post.get(post_id, ()))

    def get_likes(self, post_id: int) -> set[str]:
        """Return a copy of the set of usernames who liked a post.

        Time Complexity: O(L) where L is the like count
        """
        return set(self._likes_by_post.get(post_id, ()))

    # ------------------------------------------------------------------
    # Nested Comments / Replies (Tree)
    # ------------------------------------------------------------------

    def add_comment(
        self,
        post_id: int,
        author: str,
        text: str,
        parent_id: int | None = None,
        timestamp: float | None = None,
    ) -> dict:
        """Add a top-level comment or nested reply to a post's comment tree.

        Uses ``_comment_index`` for O(1) average parent lookup when replying.

        Time Complexity: O(1) average
        """
        if post_id not in self._post_owner:
            raise ValueError(f"Post {post_id} does not exist.")
        clean_author = author.strip()
        clean_text = text.strip()
        if not clean_author:
            raise ValueError("Author cannot be empty.")
        if not clean_text:
            raise ValueError("Comment text cannot be empty.")

        parent_node: CommentNode | None = None
        if parent_id is not None:
            parent_node = self._comment_index.get(parent_id)
            if parent_node is None or parent_node.post_id != post_id:
                raise ValueError(f"Parent comment {parent_id} not found on post {post_id}.")

        ts = time.time() if timestamp is None else float(timestamp)
        node = CommentNode(
            comment_id=self._next_comment_id,
            post_id=post_id,
            author=clean_author,
            text=clean_text,
            timestamp=ts,
            parent_id=parent_id,
        )
        self._next_comment_id += 1
        self._comment_index[node.id] = node
        self._comment_counts[post_id] = self._comment_counts.get(post_id, 0) + 1

        if parent_node is None:
            self._comments_by_post.setdefault(post_id, []).append(node)
        else:
            parent_node.children.append(node)

        return node.to_dict()

    def get_comments(self, post_id: int) -> list[dict]:
        """Return the nested comment thread tree for a post via DFS traversal.

        Time Complexity: O(C) where C is the total number of comments on the post
        """
        roots = self._comments_by_post.get(post_id, [])
        return [root.to_dict() for root in roots]

    def comment_count(self, post_id: int) -> int:
        """Return total comments + nested replies on a post in O(1) time.

        Time Complexity: O(1)
        """
        return self._comment_counts.get(post_id, 0)

    # ------------------------------------------------------------------
    # Trending Posts (Max-Heap via negated scores)
    # ------------------------------------------------------------------

    def trending_posts(
        self,
        user: str,
        limit: int = 10,
        now: float | None = None,
        gravity: float = 1.5,
    ) -> list[dict]:
        """Rank posts among ``user``'s connections using an age-decayed max-heap.

        Score formula:
            score = (likes + comments) / ((age_hours + 2.0) ** gravity)

        Why a heap:
        - Python's ``heapq`` is a min-heap, so storing ``(-score, -timestamp,
          post_id, ...)`` simulates a max-heap.
        - ``heapify`` builds the heap in O(M) time across M connection posts,
          and extracting only the top ``limit`` items takes O(limit * log M),
          which beats O(M log M) full sorting when limit << M.

        Time Complexity: O(M + limit * log M) where M is total posts across
            ``user``'s connections.
        """
        if limit <= 0:
            return []

        current_time = time.time() if now is None else float(now)
        connections = self._graph.neighbours(user)
        if not connections:
            return []

        max_heap: list[tuple[float, float, int, dict, int, int]] = []
        for conn in connections:
            for post in self._posts_by_user.get(conn, []):
                pid = post["id"]
                likes = self.like_count(pid)
                comments = self.comment_count(pid)
                age_hours = max(0.0, (current_time - post["timestamp"]) / 3600.0)
                score = (likes + comments) / ((age_hours + 2.0) ** gravity)
                max_heap.append(
                    (-score, -post["timestamp"], pid, post, likes, comments)
                )

        if not max_heap:
            return []

        heapq.heapify(max_heap)

        results: list[dict] = []
        while max_heap and len(results) < limit:
            neg_score, _, _, post, likes, comments = heapq.heappop(max_heap)
            item = dict(post)
            item["likes"] = likes
            item["comments"] = comments
            item["score"] = -neg_score
            results.append(item)

        return results
