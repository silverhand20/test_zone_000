from email import policy
from email.message import EmailMessage
from email.parser import BytesParser

from pydantic import BaseModel, ConfigDict


class ParsedEmail(BaseModel):
    model_config = ConfigDict(frozen=True)

    from_email: str | None
    to_email: str | None
    subject: str | None
    date: str | None
    text_body: str | None
    html_body: str | None


class InvalidEmailError(ValueError):
    pass


def _get_header(msg: EmailMessage, name: str) -> str | None:
    value = msg.get(name)
    return str(value) if value is not None else None


def parse_eml(raw_bytes: bytes) -> ParsedEmail:
    if not raw_bytes.strip():
        raise InvalidEmailError("Empty file")

    msg: EmailMessage = BytesParser(policy=policy.default).parsebytes(raw_bytes)

    text_body: str | None = None
    html_body: str | None = None

    for part in msg.walk():
        if part.is_multipart():
            continue
        content_type = part.get_content_type()
        if content_type == "text/plain" and text_body is None:
            try:
                text_body = part.get_content() or None
            except (UnicodeDecodeError, LookupError):
                pass
        elif content_type == "text/html" and html_body is None:
            try:
                html_body = part.get_content() or None
            except (UnicodeDecodeError, LookupError):
                pass

    from_email = _get_header(msg, "From")
    to_email = _get_header(msg, "To")
    subject = _get_header(msg, "Subject")
    date = _get_header(msg, "Date")

    if not any([from_email, to_email, subject, date]):
        raise InvalidEmailError("No meaningful email headers found")

    return ParsedEmail(
        from_email=from_email,
        to_email=to_email,
        subject=subject,
        date=date,
        text_body=text_body,
        html_body=html_body,
    )
