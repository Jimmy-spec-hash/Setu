"""Unit tests for core.auth.AuthManager."""

import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from core.auth import AuthManager


class TestAuthManager(unittest.TestCase):
    """Tests for PBKDF2 password hashing, signup, login, and logout."""

    def setUp(self) -> None:
        self.auth = AuthManager()

    def test_signup_unique_username_and_validation(self) -> None:
        ok, _ = self.auth.signup("alice", "s3cr3tPass!")
        self.assertTrue(ok)
        self.assertTrue(self.auth.user_exists("alice"))

        # Duplicate username rejected
        ok_dup, msg_dup = self.auth.signup("alice", "otherPass")
        self.assertFalse(ok_dup)
        self.assertIn("taken", msg_dup.lower())

        # Empty username / password rejected
        ok_empty_u, _ = self.auth.signup("   ", "pass123")
        ok_empty_p, _ = self.auth.signup("bob", "")
        self.assertFalse(ok_empty_u)
        self.assertFalse(ok_empty_p)

    def test_password_not_stored_plaintext_and_salts_are_unique(self) -> None:
        secret = "samePassword123"
        self.auth.signup("alice", secret)
        self.auth.signup("bob", secret)

        salt_a, hash_a = self.auth._credentials["alice"]
        salt_b, hash_b = self.auth._credentials["bob"]

        # Plain-text password must never appear in stored salt or hash
        self.assertNotEqual(hash_a, secret.encode("utf-8"))
        self.assertNotIn(secret.encode("utf-8"), hash_a)
        self.assertNotIn(secret.encode("utf-8"), salt_a)

        # Random per-user salt ensures identical passwords produce different hashes
        self.assertNotEqual(salt_a, salt_b)
        self.assertNotEqual(hash_a, hash_b)
        self.assertEqual(len(salt_a), AuthManager.SALT_BYTES)
        self.assertEqual(len(hash_a), 32)  # SHA-256 digest size

    def test_login_success_and_failure(self) -> None:
        self.auth.signup("alice", "correctHorse")

        token = self.auth.login("alice", "correctHorse")
        self.assertIsNotNone(token)
        self.assertEqual(self.auth.get_username(token), "alice")
        self.assertEqual(self.auth._sessions[token], "alice")

        # Wrong password and unknown user fail cleanly
        self.assertIsNone(self.auth.login("alice", "wrongHorse"))
        self.assertIsNone(self.auth.login("unknown", "correctHorse"))

    def test_logout_invalidates_session_only_for_that_token(self) -> None:
        self.auth.signup("alice", "pass123")
        token1 = self.auth.login("alice", "pass123")
        token2 = self.auth.login("alice", "pass123")

        self.assertNotEqual(token1, token2)
        self.assertTrue(self.auth.logout(token1))
        self.assertIsNone(self.auth.get_username(token1))
        # Second session remains active until logged out
        self.assertEqual(self.auth.get_username(token2), "alice")
        # Logging out an unknown or already-logged-out token returns False
        self.assertFalse(self.auth.logout(token1))
        self.assertFalse(self.auth.logout("nonexistent-token"))


if __name__ == "__main__":
    unittest.main()
