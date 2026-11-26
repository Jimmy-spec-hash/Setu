"""Unit tests for core.trie.Trie and core.user_store.UserStore."""

import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from core.trie import Trie
from core.user_store import UserStore


class TestTrie(unittest.TestCase):
    """Tests for custom Trie insert, delete, and starts_with operations."""

    def test_insert_and_starts_with(self) -> None:
        trie = Trie()
        trie.insert("Alice")
        trie.insert("alicia")
        trie.insert("bob")

        self.assertEqual(trie.starts_with("al"), ["alice", "alicia"])
        self.assertEqual(trie.starts_with("AL"), ["alice", "alicia"])
        self.assertEqual(trie.starts_with("bo"), ["bob"])
        self.assertEqual(trie.starts_with("xyz"), [])

    def test_limit_and_deduplication(self) -> None:
        trie = Trie()
        for i in range(15):
            trie.insert(f"user_{i:02d}", f"user_{i:02d}")
        # Index same user under an extra word sharing prefix "us"
        trie.insert("useful_name", "user_00")

        results = trie.starts_with("us", limit=5)
        self.assertEqual(len(results), 5)
        self.assertEqual(len(set(results)), 5)  # no duplicates
        self.assertEqual(trie.starts_with("us", limit=0), [])

    def test_delete_single_item_preserves_shared_word(self) -> None:
        trie = Trie()
        trie.insert("sharma", "rahul_s")
        trie.insert("sharma", "priya_s")

        self.assertTrue(trie.delete("sharma", "rahul_s"))
        self.assertEqual(trie.starts_with("sha"), ["priya_s"])

        # Deleting missing item or word returns False
        self.assertFalse(trie.delete("sharma", "rahul_s"))
        self.assertFalse(trie.delete("unknown"))

        # Deleting last item prunes the branch cleanly
        self.assertTrue(trie.delete("sharma", "priya_s"))
        self.assertEqual(trie.starts_with("sha"), [])


class TestUserStoreAndTrieSync(unittest.TestCase):
    """Tests for UserStore hash table lookups and Trie synchronization."""

    def setUp(self) -> None:
        self.store = UserStore()
        self.store.add_user(
            username="alice_j",
            name="Alice Johnson",
            programme="B.Tech CSE",
            year=2,
            bio="Interested in systems and ML",
            skills=["Python", "C++"],
        )
        self.store.add_user(
            username="bob_j",
            name="Bob Johnson",
            programme="B.Tech ECE",
            year=3,
            bio="Embedded robotics",
            skills=["C", "ROS"],
        )
        self.store.add_user(
            username="carol",
            name="Carol Verma",
            programme="B.Sc CS",
            year=1,
            bio="Competitive programmer",
            skills=["Python", "Graphs"],
        )

    def test_signup_lookup_and_duplicate_rejection(self) -> None:
        self.assertTrue(self.store.exists("alice_j"))
        profile = self.store.get_user("alice_j")
        self.assertIsNotNone(profile)
        self.assertEqual(profile["name"], "Alice Johnson")
        self.assertEqual(profile["programme"], "B.Tech CSE")
        self.assertEqual(profile["year"], 2)
        self.assertEqual(profile["skills"], ["Python", "C++"])

        # Duplicate username rejected
        self.assertFalse(self.store.add_user("alice_j", "Another Alice"))
        # Empty username rejected
        self.assertFalse(self.store.add_user("   ", "Blank"))
        self.assertIsNone(self.store.get_user("missing_user"))

    def test_prefix_search_indexes_username_and_each_name_word(self) -> None:
        # Match by username prefix
        self.assertEqual(self.store.trie.starts_with("alice_"), ["alice_j"])
        # Match by first name word (case-insensitive)
        self.assertEqual(self.store.trie.starts_with("Ali"), ["alice_j"])
        # Match by last name word shared by two users (deduplicated)
        self.assertEqual(self.store.trie.starts_with("john"), ["alice_j", "bob_j"])
        # Match via UserStore helper returns full profile dicts
        profiles = self.store.search_prefix("ver")
        self.assertEqual([p["username"] for p in profiles], ["carol"])

    def test_update_profile_keeps_trie_in_sync(self) -> None:
        # Change Carol Verma -> Carol Nair
        self.assertTrue(
            self.store.update_profile(
                "carol",
                name="Carol Nair",
                year=2,
                skills=["Python", "Tries"],
            )
        )
        # Old last name must no longer match carol
        self.assertEqual(self.store.trie.starts_with("ver"), [])
        # New last name must match carol
        self.assertEqual(self.store.trie.starts_with("nai"), ["carol"])
        # Username matching first name must still remain indexed when name changes
        self.assertTrue(self.store.update_profile("carol", name="Priya Nair"))
        self.assertEqual(self.store.trie.starts_with("car"), ["carol"])
        self.assertEqual(self.store.trie.starts_with("pri"), ["carol"])

        # Nonexistent user returns False
        self.assertFalse(self.store.update_profile("ghost", name="Ghost"))

    def test_update_profile_preserves_other_users_sharing_name_word(self) -> None:
        # Alice Johnson changes last name to Patel; Bob Johnson must remain searchable
        self.store.update_profile("alice_j", name="Alice Patel")
        self.assertEqual(self.store.trie.starts_with("john"), ["bob_j"])
        self.assertEqual(self.store.trie.starts_with("pat"), ["alice_j"])

    def test_delete_user_removes_from_store_and_trie(self) -> None:
        self.assertTrue(self.store.delete_user("bob_j"))
        self.assertFalse(self.store.exists("bob_j"))
        self.assertIsNone(self.store.get_user("bob_j"))
        self.assertEqual(self.store.trie.starts_with("bob"), [])
        # Alice Johnson is still indexed under "john"
        self.assertEqual(self.store.trie.starts_with("john"), ["alice_j"])
        self.assertFalse(self.store.delete_user("bob_j"))


if __name__ == "__main__":
    unittest.main()
