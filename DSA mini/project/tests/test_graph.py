"""Unit tests for core.graph.Graph."""

import os
import sys
import unittest

# Ensure project/ is importable when running tests from any working directory.
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from core.graph import Graph


class TestGraph(unittest.TestCase):
    """Tests for Graph operations, BFS algorithms, and edge cases."""

    def setUp(self) -> None:
        self.g = Graph()
        for user in ["alice", "bob", "carol", "dave", "eve", "frank"]:
            self.g.add_user(user)

    def test_add_and_remove_user(self) -> None:
        g = Graph()
        self.assertTrue(g.add_user("alice"))
        self.assertFalse(g.add_user("alice"))  # duplicate user
        self.assertTrue(g.add_user("bob"))
        self.assertTrue(g.add_edge("alice", "bob"))

        self.assertTrue(g.remove_user("alice"))
        self.assertFalse(g.remove_user("alice"))  # already removed
        self.assertFalse(g.are_connected("alice", "bob"))
        self.assertEqual(g.degree("bob"), 0)
        self.assertEqual(g.neighbours("alice"), set())

    def test_add_edge_and_undirected_symmetry(self) -> None:
        self.assertTrue(self.g.add_edge("alice", "bob"))
        self.assertTrue(self.g.are_connected("alice", "bob"))
        self.assertTrue(self.g.are_connected("bob", "alice"))
        self.assertEqual(self.g.neighbours("alice"), {"bob"})
        self.assertEqual(self.g.neighbours("bob"), {"alice"})
        self.assertEqual(self.g.degree("alice"), 1)
        self.assertEqual(self.g.degree("bob"), 1)

    def test_self_edge_rejected(self) -> None:
        self.assertFalse(self.g.add_edge("alice", "alice"))
        self.assertFalse(self.g.are_connected("alice", "alice"))
        self.assertEqual(self.g.neighbours("alice"), set())
        self.assertEqual(self.g.degree("alice"), 0)

    def test_duplicate_edge_ignored(self) -> None:
        self.assertTrue(self.g.add_edge("alice", "bob"))
        self.assertFalse(self.g.add_edge("alice", "bob"))
        self.assertFalse(self.g.add_edge("bob", "alice"))
        self.assertEqual(self.g.degree("alice"), 1)
        self.assertEqual(self.g.degree("bob"), 1)

    def test_add_edge_missing_user(self) -> None:
        self.assertFalse(self.g.add_edge("alice", "unknown"))
        self.assertFalse(self.g.add_edge("unknown", "alice"))
        self.assertEqual(self.g.degree("alice"), 0)

    def test_remove_edge(self) -> None:
        self.g.add_edge("alice", "bob")
        self.assertTrue(self.g.remove_edge("alice", "bob"))
        self.assertFalse(self.g.remove_edge("alice", "bob"))
        self.assertFalse(self.g.are_connected("alice", "bob"))
        self.assertFalse(self.g.are_connected("bob", "alice"))
        self.assertEqual(self.g.degree("alice"), 0)
        self.assertEqual(self.g.degree("bob"), 0)

    def test_neighbours_returns_copy(self) -> None:
        self.g.add_edge("alice", "bob")
        nbrs = self.g.neighbours("alice")
        nbrs.add("carol")
        self.assertEqual(self.g.neighbours("alice"), {"bob"})

    def test_degree_of_connection(self) -> None:
        # Chain: alice - bob - carol - dave - eve; frank is isolated
        self.g.add_edge("alice", "bob")
        self.g.add_edge("bob", "carol")
        self.g.add_edge("carol", "dave")
        self.g.add_edge("dave", "eve")

        self.assertEqual(self.g.degree_of_connection("alice", "bob"), 1)
        self.assertEqual(self.g.degree_of_connection("alice", "carol"), 2)
        self.assertEqual(self.g.degree_of_connection("alice", "dave"), 3)
        self.assertIsNone(self.g.degree_of_connection("alice", "eve"))    # 4 hops -> None
        self.assertIsNone(self.g.degree_of_connection("alice", "frank"))  # unreachable -> None
        self.assertIsNone(self.g.degree_of_connection("alice", "alice"))  # same user -> None
        self.assertIsNone(self.g.degree_of_connection("alice", "ghost"))  # missing user -> None

    def test_shortest_path(self) -> None:
        # Diamond + tail:
        # alice - bob - dave - eve
        #   \           /
        #    -- carol --
        # Shortcut alice - dave makes shortest path to eve length 2 edges
        self.g.add_edge("alice", "bob")
        self.g.add_edge("bob", "dave")
        self.g.add_edge("alice", "carol")
        self.g.add_edge("carol", "dave")
        self.g.add_edge("dave", "eve")

        path = self.g.shortest_path("alice", "eve")
        self.assertEqual(len(path), 4)
        self.assertEqual(path[0], "alice")
        self.assertEqual(path[-1], "eve")
        self.assertEqual(path[2], "dave")
        self.assertIn(path[1], {"bob", "carol"})

        # Adding shortcut reduces shortest path length to 3 nodes
        self.g.add_edge("alice", "dave")
        self.assertEqual(self.g.shortest_path("alice", "eve"), ["alice", "dave", "eve"])

    def test_shortest_path_edge_cases(self) -> None:
        self.g.add_edge("alice", "bob")
        self.assertEqual(self.g.shortest_path("alice", "alice"), ["alice"])
        self.assertEqual(self.g.shortest_path("alice", "frank"), [])  # unreachable
        self.assertEqual(self.g.shortest_path("alice", "ghost"), [])  # missing user

    def test_mutual_connections(self) -> None:
        self.g.add_edge("alice", "bob")
        self.g.add_edge("alice", "carol")
        self.g.add_edge("dave", "bob")
        self.g.add_edge("dave", "carol")
        self.g.add_edge("dave", "eve")

        self.assertEqual(self.g.mutual_connections("alice", "dave"), {"bob", "carol"})
        self.assertEqual(self.g.mutual_connections("alice", "frank"), set())
        self.assertEqual(self.g.mutual_connections("alice", "alice"), set())
        self.assertEqual(self.g.mutual_connections("alice", "ghost"), set())

    def test_suggest_people_jaccard_ranking_and_2_hop_filter(self) -> None:
        # alice connected to: bob, carol (deg(alice) = 2)
        # dave connected to: bob, carol (2 mutual -> union = 2 + 2 - 2 = 2 -> J = 1.0)
        # eve connected to: bob, frank (1 mutual -> union = 2 + 2 - 1 = 3 -> J = 1/3)
        # frank is 3 hops from alice (via bob - eve - frank) -> must NOT appear
        self.g.add_edge("alice", "bob")
        self.g.add_edge("alice", "carol")
        self.g.add_edge("dave", "bob")
        self.g.add_edge("dave", "carol")
        self.g.add_edge("eve", "bob")
        self.g.add_edge("eve", "frank")

        suggestions = self.g.suggest_people("alice", k=10)
        self.assertEqual([s["username"] for s in suggestions], ["dave", "eve"])
        self.assertAlmostEqual(suggestions[0]["score"], 1.0)
        self.assertEqual(suggestions[0]["mutual_count"], 2)
        self.assertAlmostEqual(suggestions[1]["score"], 1 / 3)
        self.assertEqual(suggestions[1]["mutual_count"], 1)

    def test_suggest_people_tie_breaker_mutual_count(self) -> None:
        # Construct two candidates with identical Jaccard = 0.5 but different mutual_count:
        # user: u connected to f1, f2 (deg(u) = 2)
        # c1 connected to f1 (1 mutual; union = 2 + 1 - 1 = 2 -> J = 1/2 = 0.5)
        # c2 connected to f1, f2, x1, x2 (2 mutual; union = 2 + 4 - 2 = 4 -> J = 2/4 = 0.5)
        g = Graph()
        for name in ["u", "f1", "f2", "c1", "c2", "x1", "x2"]:
            g.add_user(name)
        g.add_edge("u", "f1")
        g.add_edge("u", "f2")
        g.add_edge("c1", "f1")
        g.add_edge("c2", "f1")
        g.add_edge("c2", "f2")
        g.add_edge("c2", "x1")
        g.add_edge("c2", "x2")

        suggestions = g.suggest_people("u", k=5)
        self.assertEqual([s["username"] for s in suggestions], ["c2", "c1"])
        self.assertAlmostEqual(suggestions[0]["score"], 0.5)
        self.assertEqual(suggestions[0]["mutual_count"], 2)
        self.assertAlmostEqual(suggestions[1]["score"], 0.5)
        self.assertEqual(suggestions[1]["mutual_count"], 1)

    def test_suggest_people_top_k_and_edge_cases(self) -> None:
        self.g.add_edge("alice", "bob")
        self.g.add_edge("bob", "carol")
        self.g.add_edge("bob", "dave")
        self.g.add_edge("bob", "eve")

        top_2 = self.g.suggest_people("alice", k=2)
        self.assertEqual(len(top_2), 2)

        self.assertEqual(self.g.suggest_people("frank", k=5), [])   # isolated user
        self.assertEqual(self.g.suggest_people("ghost", k=5), [])   # missing user
        self.assertEqual(self.g.suggest_people("alice", k=0), [])   # k <= 0


if __name__ == "__main__":
    unittest.main()
