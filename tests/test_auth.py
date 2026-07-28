"""
Unit tests for JWT Authentication and password hashing in core/auth.py.
"""

from core.auth import hash_password, verify_password, create_access_token, verify_token


def test_password_hashing():
    password = "MySecurePassword2026!"
    hashed = hash_password(password)

    assert hashed != password
    assert verify_password(password, hashed) is True
    assert verify_password("WrongPassword", hashed) is False


def test_jwt_token_generation_and_verification():
    user_id = "user_12345"
    username = "testuser"

    token = create_access_token(user_id=user_id, username=username)
    assert isinstance(token, str)
    assert len(token) > 20

    payload = verify_token(token)
    assert payload["sub"] == user_id
    assert payload["username"] == username
