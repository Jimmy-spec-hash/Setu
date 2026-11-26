"""In-memory user profile store backed by a Python dict (hash table) and Trie.

All user lookups run in O(1) average time via the hash table, while prefix
autocomplete stays automatically synchronized with a core.trie.Trie.
"""

from core.trie import Trie


class UserStore:
    """Hash-table-based user directory synchronized with a Trie search index.

    Why Python dict:
    - Python's ``dict`` is an open-addressing hash table keyed by username,
      giving O(1) average-time user lookup, insertion, update, and deletion.
    - Keeping a ``Trie`` alongside the dict gives fast prefix search over
      usernames and name words without linearly scanning every user profile.
    """

    def __init__(self, trie: Trie | None = None) -> None:
        """Initialize an empty user store and attach (or create) a Trie index.

        Time Complexity: O(1)
        """
        self._users: dict[str, dict] = {}
        self.trie = trie if trie is not None else Trie()

    def _index_user(self, username: str, name: str) -> None:
        """Index a user's username and every lowercased word of their name."""
        self.trie.insert(username, username)
        for word in name.lower().split():
            self.trie.insert(word, username)

    def _deindex_user(self, username: str, name: str) -> None:
        """Remove a user's username and name words from the Trie."""
        self.trie.delete(username, username)
        for word in name.lower().split():
            self.trie.delete(word, username)

    @staticmethod
    def _copy_profile(profile: dict) -> dict:
        """Return a safe shallow copy of a profile (including a fresh skills list)."""
        copied = dict(profile)
        copied["skills"] = list(profile["skills"])
        return copied

    def add_user(
        self,
        username: str,
        name: str,
        programme: str = "",
        year: int | str = 1,
        bio: str = "",
        skills: list[str] | None = None,
    ) -> bool:
        """Add a new user profile and index it in the Trie.

        Returns False if username is empty or already exists.

        Time Complexity: O(L + W) where L is len(username) and W is total
            characters across words in ``name`` (O(1) hash table insert + Trie inserts).
        """
        clean_username = username.strip()
        if not clean_username or clean_username in self._users:
            return False

        profile = {
            "username": clean_username,
            "name": name.strip(),
            "programme": programme.strip(),
            "year": year,
            "bio": bio.strip(),
            "skills": list(skills) if skills is not None else [],
        }
        self._users[clean_username] = profile
        self._index_user(clean_username, profile["name"])
        return True

    def get_user(self, username: str) -> dict | None:
        """Look up a user's profile by username in O(1) average time.

        Returns a copy of the profile dict, or None if not found.

        Time Complexity: O(1) average (plus O(S) to copy S skills)
        """
        profile = self._users.get(username)
        if profile is None:
            return None
        return self._copy_profile(profile)

    def exists(self, username: str) -> bool:
        """Return True if username is registered in the store.

        Time Complexity: O(1) average
        """
        return username in self._users

    def update_profile(
        self,
        username: str,
        name: str | None = None,
        programme: str | None = None,
        year: int | str | None = None,
        bio: str | None = None,
        skills: list[str] | None = None,
    ) -> bool:
        """Update fields of an existing user's profile and keep Trie in sync.

        If ``name`` changes, old name words are removed from the Trie, new name
        words are inserted, and the username index is preserved even if the old
        name shared a word with the username.

        Time Complexity: O(W_old + W_new + L) when name changes, else O(1) average
        """
        profile = self._users.get(username)
        if profile is None:
            return False

        if name is not None:
            new_name = name.strip()
            old_name = profile["name"]
            if new_name != old_name:
                for word in old_name.lower().split():
                    self.trie.delete(word, username)
                profile["name"] = new_name
                # Re-ensure username remains indexed if a removed name word matched it.
                self._index_user(username, new_name)

        if programme is not None:
            profile["programme"] = programme.strip()
        if year is not None:
            profile["year"] = year
        if bio is not None:
            profile["bio"] = bio.strip()
        if skills is not None:
            profile["skills"] = list(skills)

        return True

    def delete_user(self, username: str) -> bool:
        """Remove a user from the store and de-index them from the Trie.

        Time Complexity: O(L + W) where L is len(username) and W is name length
        """
        profile = self._users.pop(username, None)
        if profile is None:
            return False

        self._deindex_user(username, profile["name"])
        return True

    def list_users(self) -> list[dict]:
        """Return copies of all stored user profiles.

        Time Complexity: O(U) where U is the number of users
        """
        return [self._copy_profile(p) for p in self._users.values()]

    def search_prefix(self, prefix: str, limit: int = 10) -> list[dict]:
        """Search users by username or name-word prefix using the Trie.

        Time Complexity: O(P + M + K) where P is prefix length, M is visited
            Trie nodes, and K is the number of matched profiles (<= limit).
        """
        usernames = self.trie.starts_with(prefix, limit=limit)
        return [self._copy_profile(self._users[u]) for u in usernames if u in self._users]
