from pathlib import Path

import pytest

from app.services.eml_parser import InvalidEmailError, ParsedEmail, parse_eml

FIXTURES = Path(__file__).parent / "fixtures"


def test_valid_eml_returns_parsed_email():
    raw = (FIXTURES / "test.eml").read_bytes()
    result = parse_eml(raw)
    assert isinstance(result, ParsedEmail)


def test_valid_eml_extracts_headers():
    raw = (FIXTURES / "test.eml").read_bytes()
    result = parse_eml(raw)
    assert "alice@example.com" in (result.from_email or "")
    assert "bob@example.com" in (result.to_email or "")
    assert result.subject == "Test Assignment Email"
    assert result.date is not None


def test_valid_eml_extracts_both_bodies():
    raw = (FIXTURES / "test.eml").read_bytes()
    result = parse_eml(raw)
    assert result.text_body and "plain text" in result.text_body
    assert result.html_body and "<html>" in result.html_body


def test_empty_bytes_raises_invalid_email_error():
    with pytest.raises(InvalidEmailError):
        parse_eml(b"")


def test_whitespace_only_raises_invalid_email_error():
    with pytest.raises(InvalidEmailError):
        parse_eml(b"   \r\n   ")


def test_no_email_structure_raises_invalid_email_error():
    with pytest.raises(InvalidEmailError):
        parse_eml(b"NOTANEMAIL")


def test_invalid_email_error_is_value_error():
    # InvalidEmailError must be catchable as ValueError for the API 422 mapping
    with pytest.raises(ValueError):
        parse_eml(b"")
