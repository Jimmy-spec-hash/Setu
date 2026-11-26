"""In-memory authentication and session management using PBKDF2-HMAC-SHA256.

Passwords are never stored in plain text. Each user gets a random 16-byte
per-user salt via os.urandom, hashed with hashlib.pbkdf2_hmac, and verified
in constant time via hmac.compare_digest. Active sessions live in a Python
dict mapping token -> username for O(1) average session lookup.
"""

import hashlib
import hmac
import os


class AuthManager:
    """Manages user signup, login, logout, and active session tokens.

    Why these data structures:
    - ``_credentials`` (dict[str, tuple[bytes, bytes]]): maps username to
      (salt, password_hash) in O(1) average time.
    - ``_sessions`` (dict[str, str]): maps random session token -> username in
      O(1) average time for request authentication and O(1) logout removal.
    """

    SALT_BYTES = 16
    TOKEN_BYTES = 32
    HASH_ITERATIONS = 100_000

    def __init__(self, iterations: int = HASH_ITERATIONS) -> None:
        """Initialize empty credential and session hash tables.

        Time Complexity: O(1)
        """
        self._iterations = iterations
        self._credentials: dict[str, tuple[bytes, bytes]] = {}
        self._sessions: dict[str, str] = {}

    def _hash_password(self, password: str, salt: bytes) -> bytes:
        """Derive a 32-byte key from password and salt using PBKDF2-HMAC-SHA256.

        PBKDF2 stretches the password across many HMAC-SHA256 iterations so
        offline brute-force attempts are computationally expensive.

        Time Complexity: O(I) where I is the iteration count (constant per call)
        """
        return hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt,
            self._iterations,
        )

    def signup(self, username: str, password: str) -> tuple[bool, str]:
        """Register a new user with a unique username and salted password hash.

        Never stores the plain-text password. Returns (ok, message).

        Time Complexity: O(1) average dict lookup/insert + O(I) PBKDF2 hashing
        """
        clean_username = username.strip()
        if not clean_username:
            return False, "Username cannot be empty."
        if not password:
            return False, "Password cannot be empty."
        if clean_username in self._credentials:
            return False, f"Username '{clean_username}' is already taken."

        salt = os.urandom(self.SALT_BYTES)
        password_hash = self._hash_password(password, salt)
        self._credentials[clean_username] = (salt, password_hash)
        return True, f"User '{clean_username}' registered successfully."

    def login(self, username: str, password: str) -> str | None:
        """Verify credentials using constant-time comparison and return a token.

        Returns a new session token string on success, or None if the username
        does not exist or the password does not match.

        Time Complexity: O(1) average dict lookup/insert + O(I) PBKDF2 hashing
        """
        clean_username = username.strip()
        creds = self._credentials.get(clean_username)
        if creds is None:
            return None

        salt, stored_hash = creds
        candidate_hash = self._hash_password(password, salt)

        # hmac.compare_digest prevents timing side-channel leaks.
        if not hmac.compare_digest(candidate_hash, stored_hash):
            return None

        token = os.urandom(self.TOKEN_BYTES).hex()
        self._sessions[token] = clean_username
        return token

    def logout(self, token: str) -> bool:
        """Invalidate an active session token.

        Returns True if the token was active and removed, False otherwise.

        Time Complexity: O(1) average
        """
        return self._sessions.pop(token, None) is not None

    def get_username(self, token: str) -> str | None:
        """Return the username associated with a session token, or None.

        Time Complexity: O(1) average
        """
        return self._sessions.get(token)

    def user_exists(self, username: str) -> bool:
        """Return True if a username has registered credentials.

        Time Complexity: O(1) average
        """
        return username.strip() in self._credentials

    def get_credentials(self, username: str) -> tuple[bytes, bytes] | None:
        """Return (salt, password_hash) for persistence, or None if absent.

        Time Complexity: O(1) average
        """
        return self._credentials.get(username.strip())

    def load_credentials(self, username: str, salt: bytes, password_hash: bytes) -> None:
        """Load pre-hashed (salt, password_hash) from storage into memory.

        Time Complexity: O(1) average
        """
        clean_username = username.strip()
        if clean_username:
            self._credentials[clean_username] = (salt, password_hash)
