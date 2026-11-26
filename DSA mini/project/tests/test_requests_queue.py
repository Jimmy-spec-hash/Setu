"""Unit tests for core.requests_queue.RequestsQueue."""

import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from core.graph import Graph
from core.requests_queue import RequestsQueue


class TestRequestsQueue(unittest.TestCase):
    """Tests for pending connection requests lifecycle and validation rules."""

    def setUp(self) -> None:
        self.graph = Graph()
        for user in ["alice", "bob", "carol", "dave"]:
            self.graph.add_user(user)
        self.rq = RequestsQueue(self.graph)

    def test_send_and_list_incoming_fifo_and_outgoing(self) -> None:
        ok1, _ = self.rq.send_request("bob", "alice")
        ok2, _ = self.rq.send_request("carol", "alice")
        ok3, _ = self.rq.send_request("bob", "dave")

        self.assertTrue(ok1)
        self.assertTrue(ok2)
        self.assertTrue(ok3)

        # Incoming requests preserve FIFO arrival order
        self.assertEqual(self.rq.list_incoming("alice"), ["bob", "carol"])
        self.assertEqual(self.rq.list_incoming("dave"), ["bob"])
        self.assertEqual(self.rq.list_incoming("bob"), [])

        # Outgoing requests reflect pending directed edges
        self.assertEqual(self.rq.list_outgoing("bob"), ["alice", "dave"])
        self.assertEqual(self.rq.list_outgoing("carol"), ["alice"])
        self.assertEqual(self.rq.list_outgoing("alice"), [])

    def test_cannot_send_to_self(self) -> None:
        ok, msg = self.rq.send_request("alice", "alice")
        self.assertFalse(ok)
        self.assertIn("yourself", msg.lower())
        self.assertEqual(self.rq.list_incoming("alice"), [])
        self.assertEqual(self.rq.list_outgoing("alice"), [])

    def test_cannot_send_if_already_connected(self) -> None:
        self.graph.add_edge("alice", "bob")
        ok, msg = self.rq.send_request("alice", "bob")
        self.assertFalse(ok)
        self.assertIn("already connected", msg.lower())

    def test_cannot_send_duplicate_request(self) -> None:
        ok1, _ = self.rq.send_request("alice", "bob")
        ok2, msg = self.rq.send_request("alice", "bob")
        self.assertTrue(ok1)
        self.assertFalse(ok2)
        self.assertIn("already pending", msg.lower())
        self.assertEqual(self.rq.list_incoming("bob"), ["alice"])

    def test_reverse_pending_request_rejected_with_clear_message(self) -> None:
        ok1, _ = self.rq.send_request("bob", "alice")
        ok2, msg = self.rq.send_request("alice", "bob")

        self.assertTrue(ok1)
        self.assertFalse(ok2)
        self.assertIn("bob", msg)
        self.assertIn("already sent", msg.lower())
        self.assertEqual(self.rq.list_incoming("bob"), [])
        self.assertEqual(self.rq.list_incoming("alice"), ["bob"])

    def test_accept_adds_undirected_edge_and_clears_pending(self) -> None:
        self.rq.send_request("alice", "bob")
        ok, _ = self.rq.accept("bob", "alice")

        self.assertTrue(ok)
        self.assertTrue(self.graph.are_connected("alice", "bob"))
        self.assertTrue(self.graph.are_connected("bob", "alice"))
        self.assertEqual(self.rq.list_incoming("bob"), [])
        self.assertEqual(self.rq.list_outgoing("alice"), [])

        # Missing request cannot be accepted again
        ok_again, _ = self.rq.accept("bob", "alice")
        self.assertFalse(ok_again)

    def test_reject_removes_pending_without_connecting(self) -> None:
        self.rq.send_request("alice", "bob")
        ok, _ = self.rq.reject("bob", "alice")

        self.assertTrue(ok)
        self.assertFalse(self.graph.are_connected("alice", "bob"))
        self.assertEqual(self.rq.list_incoming("bob"), [])
        self.assertEqual(self.rq.list_outgoing("alice"), [])

        # Re-sending after rejection is allowed
        ok_resend, _ = self.rq.send_request("alice", "bob")
        self.assertTrue(ok_resend)

        # Rejecting nonexistent request returns False
        ok_missing, _ = self.rq.reject("bob", "carol")
        self.assertFalse(ok_missing)

    def test_cancel_by_sender_removes_pending(self) -> None:
        self.rq.send_request("alice", "bob")
        # Receiver cannot cancel via cancel(receiver, sender)
        ok_wrong_actor, _ = self.rq.cancel("bob", "alice")
        self.assertFalse(ok_wrong_actor)

        ok, _ = self.rq.cancel("alice", "bob")
        self.assertTrue(ok)
        self.assertFalse(self.graph.are_connected("alice", "bob"))
        self.assertEqual(self.rq.list_incoming("bob"), [])
        self.assertEqual(self.rq.list_outgoing("alice"), [])

        # Cancelling again returns False
        ok_again, _ = self.rq.cancel("alice", "bob")
        self.assertFalse(ok_again)


if __name__ == "__main__":
    unittest.main()
