"""
One-time Gmail OAuth setup.

Run this once from a terminal:
    python authenticate_gmail.py

It opens a browser, asks you to sign in to your Google account, and saves
the token to credentials/gmail_token.json.  After that, vcom_daily.py
refreshes the token automatically and you never need to run this again
(unless you delete gmail_token.json or revoke access).
"""

from pathlib import Path
from google_auth_oauthlib.flow import InstalledAppFlow

GMAIL_SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]
BASE_DIR     = Path(__file__).parent
OAUTH_FILE   = BASE_DIR / "credentials" / "gmail_oauth.json"
TOKEN_FILE   = BASE_DIR / "credentials" / "gmail_token.json"

if not OAUTH_FILE.exists():
    raise FileNotFoundError(
        f"OAuth client secrets not found at {OAUTH_FILE}\n"
        "Download it from Google Cloud Console -> APIs & Services -> Credentials."
    )

flow  = InstalledAppFlow.from_client_secrets_file(str(OAUTH_FILE), GMAIL_SCOPES)
creds = flow.run_local_server(port=0)
TOKEN_FILE.write_text(creds.to_json())
print(f"\nAuthentication successful. Token saved to: {TOKEN_FILE}")
