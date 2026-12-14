import base64
from email.generator import BytesGenerator
from email.policy import SMTP
from functools import partial
from io import BytesIO

from django.conf import settings
from django.core.mail.backends.base import BaseEmailBackend
from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import AuthorizedSession, Request
from google.oauth2.credentials import Credentials
from requests.exceptions import RequestException


GMAIL_SEND_SCOPE = "https://www.googleapis.com/auth/gmail.send"
GMAIL_TOKEN_URI = "https://oauth2.googleapis.com/token"
GMAIL_SEND_URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"


class GmailOAuth2EmailError(Exception):
    pass


class GmailOAuth2EmailBackend(BaseEmailBackend):
    def _configuration_failure(self, message):
        if self.fail_silently:
            return 0
        raise GmailOAuth2EmailError(message)

    def send_messages(self, email_messages):
        if not email_messages:
            return 0

        if not all(
            (
                settings.GMAIL_OAUTH_CLIENT_ID,
                settings.GMAIL_OAUTH_CLIENT_SECRET,
                settings.GMAIL_OAUTH_REFRESH_TOKEN,
            )
        ):
            return self._configuration_failure(
                "Gmail OAuth 2.0 credentials are not configured."
            )
        if settings.DEFAULT_FROM_EMAIL.casefold() != settings.GMAIL_SENDER_EMAIL.casefold():
            return self._configuration_failure(
                "The Gmail sender must match the authorized account."
            )
        if any(
            (email_message.from_email or settings.DEFAULT_FROM_EMAIL).casefold()
            != settings.GMAIL_SENDER_EMAIL.casefold()
            for email_message in email_messages
        ):
            return self._configuration_failure(
                "The Gmail sender must match the authorized account."
            )

        credentials = Credentials(
            token=None,
            refresh_token=settings.GMAIL_OAUTH_REFRESH_TOKEN,
            token_uri=GMAIL_TOKEN_URI,
            client_id=settings.GMAIL_OAUTH_CLIENT_ID,
            client_secret=settings.GMAIL_OAUTH_CLIENT_SECRET,
            scopes=[GMAIL_SEND_SCOPE],
        )

        try:
            credentials.refresh(
                partial(Request(), timeout=settings.GMAIL_API_TIMEOUT)
            )
            sent_count = 0
            with AuthorizedSession(credentials) as session:
                for email_message in email_messages:
                    mime_bytes = BytesIO()
                    BytesGenerator(mime_bytes, policy=SMTP).flatten(email_message.message())
                    raw_message = base64.urlsafe_b64encode(
                        mime_bytes.getvalue()
                    ).decode("ascii").rstrip("=")
                    response = session.post(
                        GMAIL_SEND_URL,
                        json={"raw": raw_message},
                        timeout=settings.GMAIL_API_TIMEOUT,
                    )
                    response.raise_for_status()
                    sent_count += 1
            return sent_count
        except (GoogleAuthError, RequestException, OSError, ValueError) as exc:
            if self.fail_silently:
                return 0
            raise GmailOAuth2EmailError("Gmail OAuth 2.0 email delivery failed.") from exc
