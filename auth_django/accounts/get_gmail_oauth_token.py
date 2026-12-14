import os
from pathlib import Path

from dotenv import load_dotenv
from google_auth_oauthlib.flow import InstalledAppFlow


SCOPE = "https://www.googleapis.com/auth/gmail.send"
AUTH_URI = "https://accounts.google.com/o/oauth2/auth"
TOKEN_URI = "https://oauth2.googleapis.com/token"


def main():
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    client_id = os.getenv("GMAIL_OAUTH_CLIENT_ID", "")
    client_secret = os.getenv("GMAIL_OAUTH_CLIENT_SECRET", "")
    if not client_id or not client_secret:
        raise SystemExit(
            "Set GMAIL_OAUTH_CLIENT_ID and GMAIL_OAUTH_CLIENT_SECRET in auth_django/.env first."
        )

    flow = InstalledAppFlow.from_client_config(
        {
            "installed": {
                "client_id": client_id,
                "client_secret": client_secret,
                "auth_uri": AUTH_URI,
                "token_uri": TOKEN_URI,
            }
        },
        scopes=[SCOPE],
    )
    credentials = flow.run_local_server(
        port=0,
        access_type="offline",
        prompt="consent",
        login_hint=os.getenv("GMAIL_SENDER_EMAIL", "creacionescamar@gmail.com"),
    )
    if not credentials.refresh_token:
        raise SystemExit(
            "Google did not return a refresh token. Revoke this app's access for the account "
            "and run the authorization again."
        )

    print("GMAIL_OAUTH_REFRESH_TOKEN (secret; keep it in auth_django/.env):")
    print(credentials.refresh_token)


if __name__ == "__main__":
    main()
