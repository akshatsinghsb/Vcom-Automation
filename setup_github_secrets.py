"""
Prints the base64-encoded credential values you need to paste into GitHub Secrets.

Run:
    python setup_github_secrets.py

Then follow the instructions printed below each value.
"""

import base64
from pathlib import Path

BASE_DIR  = Path(__file__).parent
CREDS_DIR = BASE_DIR / "credentials"

SECRETS = {
    "GSHEETS_SERVICE_ACCOUNT": CREDS_DIR / "service_account.json",
    "GMAIL_TOKEN":              CREDS_DIR / "gmail_token.json",
    "GMAIL_OAUTH":              CREDS_DIR / "gmail_oauth.json",
}

SECRETS_URL = "https://github.com/akshatsinghsb/Vcom-Automation/settings/secrets/actions/new"

print()
print("=" * 65)
print("  GitHub Secrets setup for VCOM Automation")
print("=" * 65)
print(f"\nOpen this URL for each secret:\n  {SECRETS_URL}\n")

for name, path in SECRETS.items():
    if not path.exists():
        print(f"[MISSING] {name} — file not found: {path}")
        continue
    value = base64.b64encode(path.read_bytes()).decode()
    print("-" * 65)
    print(f"Secret name : {name}")
    print(f"Secret value:")
    print(value)
    print()

print("=" * 65)
print("After adding all 3 secrets, GitHub Actions will run")
print("automatically every day at 10:00 AM IST.")
print("=" * 65)
