"""Unit tests for likes, nested comment trees, notifications, trending, communities, and undo."""

import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from core.feed import FeedManager
from core.graph import Graph
from core.notifications import NotificationManager
from core.undo import UndoManager
from core.user_store import UserStore


class TestLikesAndNestedComments(unittest.TestCase):
    """Tests for set-based likes and tree-based nested comments."""

    def setUp(self) -> None:
        self.graph = Graph()
        for u in ["alice", "bob", "carol"]:
            self.graph.add_user(u)
        self.feed = FeedManager(self.graph)
        self.post = self.feed.create_post("alice", "Hello world", timestamp=1000.0)

    def test_likes_deduplication_and_unlike(self) -> None:
        pid = self.post["id"]
        self.assertTrue(self.feed.like_post(pid, "bob"))
        self.assertFalse(self.feed.like_post(pid, "bob"))  # duplicate ignored
        self.assertTrue(self.feed.like_post(pid, "carol"))
        self.assertEqual(self.feed.like_count(pid), 2)
        self.assertEqual(self.feed.get_likes(pid), {"bob", "carol"})

        self.assertTrue(self.feed.unlike_post(pid, "bob"))
        self.assertFalse(self.feed.unlike_post(pid, "bob"))
        self.assertEqual(self.feed.like_count(pid), 1)
        self.assertFalse(self.feed.like_post(9999, "bob"))

    def test_nested_comment_tree_and_cleanup_on_delete(self) -> None:
        pid = self.post["id"]
        c1 = self.feed.add_comment(pid, "bob", "Great post!", timestamp=1010.0)
        c2 = self.feed.add_comment(
            pid, "alice", "Thanks Bob!", parent_id=c1["id"], timestamp=1020.0
        )
        c3 = self.feed.add_comment(
            pid, "carol", "Replying to reply", parent_id=c2["id"], timestamp=1030.0
        )
        self.feed.add_comment(pid, "carol", "Another root comment", timestamp=1040.0)

        self.assertEqual(self.feed.comment_count(pid), 4)
        tree = self.feed.get_comments(pid)
        self.assertEqual(len(tree), 2)
        self.assertEqual(tree[0]["text"], "Great post!")
        self.assertEqual(tree[0]["replies"][0]["id"], c2["id"])
        self.assertEqual(tree[0]["replies"][0]["replies"][0]["id"], c3["id"])

        # Invalid parent or empty comment rejected
        with self.assertRaises(ValueError):
            self.feed.add_comment(pid, "bob", "   ")
        with self.assertRaises(ValueError):
            self.feed.add_comment(pid, "bob", "Orphan", parent_id=9999)

        # Deleting post cleans up likes and comment index
        self.feed.like_post(pid, "bob")
        self.assertTrue(self.feed.delete_post(pid, "alice"))
        self.assertEqual(self.feed.like_count(pid), 0)
        self.assertEqual(self.feed.comment_count(pid), 0)
        self.assertEqual(self.feed.get_comments(pid), [])


class TestNotificationQueue(unittest.TestCase):
    """Tests for per-user deque FIFO notifications."""

    def test_fifo_enqueue_pop_peek_and_mark_read(self) -> None:
        nm = NotificationManager()
        # Self-notification is ignored
        self.assertIsNone(nm.notify_like("alice", "alice", 1))

        nm.notify_request("alice", "bob")
        nm.notify_like("alice", "carol", 10)
        nm.notify_comment("alice", "dave", 10)

        self.assertEqual(nm.unread_count("alice"), 3)
        peeked = nm.peek_notifications("alice")
        self.assertEqual([n["type"] for n in peeked], ["request", "like", "comment"])

        # Pop follows FIFO order
        first = nm.pop_notification("alice")
        self.assertEqual(first["actor"], "bob")
        self.assertEqual(first["type"], "request")
        self.assertEqual(nm.unread_count("alice"), 2)

        # Mark remaining read
        marked = nm.mark_all_read("alice")
        self.assertEqual(marked, 2)
        self.assertEqual(nm.unread_count("alice"), 0)
        self.assertEqual(nm.peek_notifications("alice", unread_only=True), [])

        # Clear empties queue
        self.assertEqual(nm.clear_notifications("alice"), 2)
        self.assertIsNone(nm.pop_notification("alice"))


class TestTrendingPosts(unittest.TestCase):
    """Tests for max-heap age-decayed trending posts among connections."""

    def test_trending_ranks_engagement_and_age_decay(self) -> None:
        graph = Graph()
        for u in ["alice", "bob", "carol", "outsider"]:
            graph.add_user(u)
        graph.add_edge("alice", "bob")
        graph.add_edge("alice", "carol")

        feed = FeedManager(graph)
        now = 100_000.0

        # Old post (24h ago) with 3 engagements
        p_old = feed.create_post("bob", "Old viral", timestamp=now - 24 * 3600)
        feed.like_post(p_old["id"], "alice")
        feed.like_post(p_old["id"], "carol")
        feed.add_comment(p_old["id"], "alice", "nice")

        # Fresh post (1h ago) with 2 engagements -> higher decayed score
        p_fresh = feed.create_post("carol", "Fresh hit", timestamp=now - 3600)
        feed.like_post(p_fresh["id"], "alice")
        feed.add_comment(p_fresh["id"], "bob", "cool")

        # Unconnected outsider post with high likes must NOT appear
        p_out = feed.create_post("outsider", "Outsider", timestamp=now)
        feed.like_post(p_out["id"], "bob")
        feed.like_post(p_out["id"], "carol")

        trending = feed.trending_posts("alice", limit=5, now=now)
        self.assertEqual([p["id"] for p in trending], [p_fresh["id"], p_old["id"]])
        self.assertGreater(trending[0]["score"], trending[1]["score"])
        self.assertEqual(trending[0]["likes"], 1)
        self.assertEqual(trending[0]["comments"], 1)


class TestCommunities(unittest.TestCase):
    """Tests for BFS connected-component community detection."""

    def test_communities_connected_components(self) -> None:
        g = Graph()
        for u in ["a", "b", "c", "d", "e", "lonely"]:
            g.add_user(u)
        g.add_edge("a", "b")
        g.add_edge("b", "c")
        g.add_edge("d", "e")

        all_comms = g.communities()
        self.assertEqual(all_comms, [["a", "b", "c"], ["d", "e"], ["lonely"]])

        # min_size=2 filters out isolated students
        multi_comms = g.communities(min_size=2)
        self.assertEqual(multi_comms, [["a", "b", "c"], ["d", "e"]])


class TestUndoStack(unittest.TestCase):
    """Tests for LIFO stack undo across delete_post, remove_connection, and profile."""

    def test_undo_delete_post_and_remove_connection_lifo_order(self) -> None:
        graph = Graph()
        graph.add_user("alice")
        graph.add_user("bob")
        graph.add_edge("alice", "bob")

        store = UserStore()
        store.add_user("alice", "Alice A", "CSE", 2, "Old bio", ["Python"])

        feed = FeedManager(graph)
        post = feed.create_post("alice", "Important post", timestamp=500.0)
        feed.like_post(post["id"], "bob")
        feed.add_comment(post["id"], "bob", "Keep this!")

        undo = UndoManager(graph=graph, feed=feed, user_store=store)

        # Action 1: delete post
        snap = feed.snapshot_post(post["id"])
        self.assertTrue(feed.delete_post(post["id"], "alice"))
        undo.record_delete_post("alice", snap)

        # Action 2: remove connection
        self.assertTrue(graph.remove_edge("alice", "bob"))
        undo.record_remove_connection("alice", "bob")

        # Action 3: update profile
        prev_prof = store.get_user("alice")
        store.update_profile("alice", name="Alice Z", bio="New bio")
        undo.record_update_profile("alice", prev_prof)

        self.assertEqual(undo.history_size("alice"), 3)

        # Undo 1 (LIFO): restores profile & Trie
        ok1, _ = undo.undo("alice")
        self.assertTrue(ok1)
        self.assertEqual(store.get_user("alice")["name"], "Alice A")
        self.assertEqual(store.trie.starts_with("z"), [])

        # Undo 2: restores connection
        ok2, _ = undo.undo("alice")
        self.assertTrue(ok2)
        self.assertTrue(graph.are_connected("alice", "bob"))

        # Undo 3: restores deleted post along with its likes and comments
        ok3, _ = undo.undo("alice")
        self.assertTrue(ok3)
        restored = feed.get_post(post["id"])
        self.assertIsNotNone(restored)
        self.assertEqual(restored["text"], "Important post")
        self.assertEqual(feed.like_count(post["id"]), 1)
        self.assertEqual(feed.comment_count(post["id"]), 1)

        # Empty stack returns False
        ok_empty, _ = undo.undo("alice")
        self.assertFalse(ok_empty)
        self.assertFalse(undo.can_undo("alice"))


if __name__ == "__main__":
    unittest.main()
