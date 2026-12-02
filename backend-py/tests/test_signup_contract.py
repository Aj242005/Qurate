import pytest
from pydantic import ValidationError

from models.userModel import UserRes, loginReq


def test_signup_needs_only_name_email_and_password():
    account = UserRes(name="Analyst", email="Analyst@Example.com", password="a-strong-password")
    assert account.email == "analyst@example.com"
    assert account.phone_number is None
    assert account.gender is None


def test_login_email_matches_normalized_signup_email():
    login = loginReq(email="Analyst@Example.com", password="a-strong-password")
    assert login.email == "analyst@example.com"


def test_short_signup_password_is_rejected():
    with pytest.raises(ValidationError):
        UserRes(name="Analyst", email="analyst@example.com", password="short")
