"""Unit tests for core.feed.FeedManager."""

import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from core.feed import FeedManager
from core.graph import Graph


class TestFeedManager(unittest.TestCase):
    """Tests for post creation, deletion, my_posts, and k-way merged home_feed."""

    def setUp(self) -> None:
        self.graph = Graph()
        for user in ["alice", "bob", "carol", "dave"]:
            self.graph.add_user(user)
        self.graph.add_edge("alice", "bob")
        self.graph.add_edge("alice", "carol")
        # dave is NOT connected to alice
        self.feed = FeedManager(self.graph)

    def test_create_post_and_my_posts_newest_first(self) -> None:
        p1 = self.feed.create_post("alice", "First post", timestamp=100.0)
        p2 = self.feed.create_post("alice", "Third post", timestamp=300.0)
        # Inserted out of chronological order -> still stored newest-first
        p3 = self.feed.create_post("alice", "Second post", timestamp=200.0)

        self.assertEqual(p1["author"], "alice")
        self.assertEqual(p1["text"], "First post")

        mine = self.feed.my_posts("alice")
        self.assertEqual([p["id"] for p in mine], [p2["id"], p3["id"], p1["id"]])
        self.assertEqual([p["timestamp"] for p in mine], [300.0, 200.0, 100.0])

        self.assertEqual(len(self.feed.my_posts("alice", limit=2)), 2)
        self.assertEqual(self.feed.my_posts("alice", limit=0), [])
        self.assertEqual(self.feed.my_posts("bob"), [])

    def test_create_post_validation(self) -> None:
        with self.assertRaises(ValueError):
            self.feed.create_post("alice", "   ")
        with self.assertRaises(ValueError):
            self.feed.create_post("   ", "Hello")

    def test_delete_post_only_owner(self) -> None:
        post = self.feed.create_post("bob", "Bob's update", timestamp=100.0)

        # Another user cannot delete Bob's post
        self.assertFalse(self.feed.delete_post(post["id"], "alice"))
        self.assertEqual(len(self.feed.my_posts("bob")), 1)

        # Owner can delete their own post
        self.assertTrue(self.feed.delete_post(post["id"], "bob"))
        self.assertEqual(self.feed.my_posts("bob"), [])

        # Deleting again or deleting nonexistent ID returns False
        self.assertFalse(self.feed.delete_post(post["id"], "bob"))
        self.assertFalse(self.feed.delete_post(9999, "bob"))

    def test_home_feed_k_way_merge_order_and_connections_only(self) -> None:
        # Connections of alice: bob and carol
        self.feed.create_post("bob", "bob-1", timestamp=10.0)
        self.feed.create_post("carol", "carol-1", timestamp=25.0)
        self.feed.create_post("bob", "bob-2", timestamp=30.0)
        self.feed.create_post("carol", "carol-2", timestamp=15.0)
        # Unconnected user dave and alice's own posts should not be in connections feed
        self.feed.create_post("dave", "dave-1", timestamp=999.0)
        self.feed.create_post("alice", "alice-1", timestamp=500.0)

        merged = self.feed.home_feed("alice", limit=20)
        self.assertEqual(
            [p["text"] for p in merged],
            ["bob-2", "carol-1", "carol-2", "bob-1"],
        )

    def test_home_feed_tie_timestamp_and_limit(self) -> None:
        # Equal timestamps across different authors must not raise TypeError
        self.feed.create_post("bob", "bob-tie", timestamp=50.0)
        self.feed.create_post("carol", "carol-tie", timestamp=50.0)
        self.feed.create_post("bob", "bob-older", timestamp=40.0)

        top_2 = self.feed.home_feed("alice", limit=2)
        self.assertEqual(len(top_2), 2)
        self.assertEqual([p["timestamp"] for p in top_2], [50.0, 50.0])

        # Edge cases
        self.assertEqual(self.feed.home_feed("dave", limit=10), [])   # no connections
        self.assertEqual(self.feed.home_feed("alice", limit=0), [])   # limit <= 0
        self.assertEqual(self.feed.home_feed("ghost", limit=10), [])  # unknown user


if __name__ == "__main__":
    unittest.main()
