"""Pending connection request manager using directed in-memory structures.

Pending requests are modeled as directed edges (sender -> receiver) kept
separate from the undirected accepted-connections Graph until accepted.
"""

from collections import deque

from core.graph import Graph


class RequestsQueue:
    """Manages pending connection requests between users in memory.

    Why these data structures:
    - ``_incoming`` (dict[str, deque[str]]): maps each receiver to a
      ``collections.deque`` of sender usernames. A deque preserves FIFO arrival
      order so users see requests in the order they arrived, with O(1) append
      at the right end.
    - ``_outgoing`` (dict[str, set[str]]): maps each sender to a ``set`` of
      receiver usernames. A set gives O(1) average lookup to detect duplicate
      outgoing requests and reverse pending requests (B -> A) before inserting
      into the deque.
    """

    def __init__(self, graph: Graph) -> None:
        """Initialize empty incoming/outgoing maps bound to an existing Graph.

        Time Complexity: O(1)
        """
        self._graph = graph
        self._incoming: dict[str, deque[str]] = {}
        self._outgoing: dict[str, set[str]] = {}

    def _has_pending(self, sender: str, receiver: str) -> bool:
        """Return True if sender -> receiver is currently pending.

        Time Complexity: O(1) average
        """
        return receiver in self._outgoing.get(sender, ())

    def _remove_pending(self, sender: str, receiver: str) -> bool:
        """Remove a pending directed request (sender -> receiver) if present.

        Time Complexity: O(R) where R is the number of incoming requests for receiver
        """
        if not self._has_pending(sender, receiver):
            return False

        self._outgoing[sender].remove(receiver)
        if not self._outgoing[sender]:
            del self._outgoing[sender]

        incoming_queue = self._incoming[receiver]
        incoming_queue.remove(sender)
        if not incoming_queue:
            del self._incoming[receiver]

        return True

    def send_request(self, sender: str, receiver: str) -> tuple[bool, str]:
        """Create a directed pending request from sender to receiver.

        Enforces:
        - Cannot send a request to yourself.
        - Cannot send if already connected in Graph.
        - Cannot send a duplicate pending request.
        - Cannot send if receiver already has a pending request to sender.

        Time Complexity: O(1) average
        """
        if sender == receiver:
            return False, "Cannot send a connection request to yourself."

        if self._graph.are_connected(sender, receiver):
            return False, f"You are already connected with {receiver}."

        if self._has_pending(sender, receiver):
            return False, f"Connection request to {receiver} is already pending."

        if self._has_pending(receiver, sender):
            return (
                False,
                f"{receiver} has already sent you a connection request. "
                "Please accept or reject it instead.",
            )

        if receiver not in self._incoming:
            self._incoming[receiver] = deque()
        self._incoming[receiver].append(sender)

        if sender not in self._outgoing:
            self._outgoing[sender] = set()
        self._outgoing[sender].add(receiver)

        return True, f"Connection request sent to {receiver}."

    def accept(self, receiver: str, sender: str) -> tuple[bool, str]:
        """Accept a pending request from sender, adding an undirected edge to Graph.

        Time Complexity: O(R) where R is the number of incoming requests for receiver
        """
        if not self._has_pending(sender, receiver):
            return False, f"No pending connection request from {sender}."

        if not self._graph.add_edge(sender, receiver):
            return (
                False,
                f"Could not connect {sender} and {receiver}; ensure both users exist.",
            )

        self._remove_pending(sender, receiver)
        return True, f"Accepted connection request from {sender}."

    def reject(self, receiver: str, sender: str) -> tuple[bool, str]:
        """Reject and remove an incoming pending request from sender.

        Time Complexity: O(R) where R is the number of incoming requests for receiver
        """
        if not self._remove_pending(sender, receiver):
            return False, f"No pending connection request from {sender}."

        return True, f"Rejected connection request from {sender}."

    def cancel(self, sender: str, receiver: str) -> tuple[bool, str]:
        """Cancel an outgoing pending request previously sent by sender.

        Time Complexity: O(R) where R is the number of incoming requests for receiver
        """
        if not self._remove_pending(sender, receiver):
            return False, f"No pending connection request to {receiver}."

        return True, f"Cancelled connection request to {receiver}."

    def list_incoming(self, user: str) -> list[str]:
        """Return incoming request senders for user in FIFO arrival order.

        Time Complexity: O(R) where R is the number of incoming requests for user
        """
        return list(self._incoming.get(user, ()))

    def list_outgoing(self, user: str) -> list[str]:
        """Return sorted list of receivers to whom user has pending requests.

        Time Complexity: O(K log K) where K is the number of outgoing requests from user
        """
        return sorted(self._outgoing.get(user, ()))
