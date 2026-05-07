from app.services.hashing import calculate_sha256


def test_same_bytes_same_hash():
    data = b"Subject: Test\r\n\r\nHello"
    assert calculate_sha256(data) == calculate_sha256(data)


def test_different_bytes_different_hash():
    assert calculate_sha256(b"aaa") != calculate_sha256(b"bbb")


def test_returns_lowercase_hex_string():
    result = calculate_sha256(b"test")
    assert result == result.lower()
    assert all(c in "0123456789abcdef" for c in result)


def test_digest_is_64_characters():
    assert len(calculate_sha256(b"test")) == 64


def test_empty_bytes_is_valid():
    assert len(calculate_sha256(b"")) == 64
