"""
VCOM Daily Orders Report
========================
Fetches the latest GoKwik Orders Report from Gmail, filters VCOM orders
(UTM Source == UTM_SOURCE_FILTER), and appends four columns:

    Shopify Order Name | Grand Total | UTM Campaign | Created At

to the correct monthly sheet (Dec'26, Jan'27, Feb'27, …) in the
Google Spreadsheet defined by SPREADSHEET_ID.

Usage
-----
  python vcom_daily.py              # process today's report (latest email)
  python vcom_daily.py --backfill   # process last 30 emails (catches missed days)

Configuration
-------------
  UTM_SOURCE_FILTER  — set to the exact UTM Source value for VCOM orders
                       (case-insensitive match).  Set to None to include
                       every order in the report without filtering.
  SPREADSHEET_ID     — Google Sheets ID from the spreadsheet URL.
"""

import io, base64, sys, requests, pandas as pd
from datetime import datetime
from pathlib import Path
import gspread
from google.oauth2.service_account import Credentials as SACredentials
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from bs4 import BeautifulSoup

# ── Config ────────────────────────────────────────────────────────────────────
BASE_DIR        = Path(__file__).parent
SERVICE_ACCOUNT = BASE_DIR / "credentials" / "service_account.json"
GMAIL_OAUTH     = BASE_DIR / "credentials" / "gmail_oauth.json"
GMAIL_TOKEN     = BASE_DIR / "credentials" / "gmail_token.json"
LOG_FILE        = BASE_DIR / "run_log.txt"

SPREADSHEET_ID     = "1hCkCa5iW6W3AK8jHua8RW4CeqSxGhqdaUP_5lNScpyc"
UTM_SOURCE_FILTER  = None        # not used — VCOM orders are identified by UTM Campaign
UTM_CAMPAIGN_PREFIX = "Vcom_"   # only rows where UTM Campaign starts with this

GMAIL_SCOPES  = ["https://www.googleapis.com/auth/gmail.readonly"]
SHEETS_SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]

MONTH_ABBR = {
    1: "Jan", 2: "Feb", 3: "Mar", 4: "Apr",
    5: "May", 6: "Jun", 7: "Jul", 8: "Aug",
    9: "Sep", 10: "Oct", 11: "Nov", 12: "Dec",
}

# ── Helpers ───────────────────────────────────────────────────────────────────
def log(msg: str):
    line = f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    print(line)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def sheet_name_for_date(dt: datetime) -> str:
    return f"{MONTH_ABBR[dt.month]}'{str(dt.year)[2:]}"


def normalise_dt(val: str) -> str:
    for fmt in (
        "%d/%m/%Y %I:%M %p",
        "%d-%m-%Y %H:%M",
        "%Y-%m-%d %H:%M:%S",
        "%d/%m/%Y %H:%M:%S",
        "%d/%m/%Y",
        "%d-%m-%Y",
    ):
        try:
            return datetime.strptime(str(val).strip(), fmt).strftime("%d-%m-%Y %H:%M")
        except ValueError:
            pass
    return str(val)


def parse_dt(val: str):
    for fmt in (
        "%d-%m-%Y %H:%M",
        "%d/%m/%Y %I:%M %p",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d",
        "%d/%m/%Y %H:%M:%S",
        "%d/%m/%Y",
        "%d-%m-%Y",
    ):
        try:
            return datetime.strptime(str(val).strip(), fmt)
        except ValueError:
            pass
    return None


# ── Gmail ─────────────────────────────────────────────────────────────────────
def gmail_service():
    creds = None
    if GMAIL_TOKEN.exists():
        creds = Credentials.from_authorized_user_file(str(GMAIL_TOKEN), GMAIL_SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(str(GMAIL_OAUTH), GMAIL_SCOPES)
            creds = flow.run_local_server(port=0)
        GMAIL_TOKEN.write_text(creds.to_json())
    return build("gmail", "v1", credentials=creds)


def get_report_messages(svc, max_results: int = 1) -> list:
    result = svc.users().messages().list(
        userId="me",
        q='from:no-reply@gokwik.co subject:"Gokwik Orders Report"',
        maxResults=max_results,
    ).execute()
    return result.get("messages", [])


def extract_download_url(svc, msg_id: str) -> str:
    msg = svc.users().messages().get(userId="me", id=msg_id, format="full").execute()
    headers = {h["name"]: h["value"] for h in msg["payload"]["headers"]}
    log(f"  Email: {headers.get('Subject', '(no subject)')}")

    def walk(payload) -> str:
        if payload.get("mimeType") == "text/html":
            data = payload.get("body", {}).get("data", "")
            return base64.urlsafe_b64decode(data).decode("utf-8", errors="ignore") if data else ""
        for part in payload.get("parts", []):
            r = walk(part)
            if r:
                return r
        return ""

    soup = BeautifulSoup(walk(msg["payload"]), "html.parser")
    for a in soup.find_all("a", href=True):
        if "s3.ap-south-1.amazonaws.com" in a["href"]:
            return a["href"]
    raise RuntimeError("S3 download URL not found in email HTML.")


# ── Report processing ─────────────────────────────────────────────────────────
def process(url: str) -> pd.DataFrame:
    log("  Downloading CSV...")
    resp = requests.get(url, timeout=120)
    resp.raise_for_status()

    df = pd.read_csv(io.StringIO(resp.text))
    df.columns = df.columns.str.strip()
    log(f"  Total rows in report: {len(df)}")

    # Filter by UTM Medium starting with "Vcom_"
    med_col_raw = next(
        (c for c in df.columns if c.lower().replace(" ", "").replace("_", "") == "utmmedium"), None
    )
    if med_col_raw is None:
        raise RuntimeError(f"UTM Medium column not found. Columns: {list(df.columns)}")

    filtered = df[
        df[med_col_raw].astype(str).str.strip().str.lower()
        .str.startswith(UTM_CAMPAIGN_PREFIX.lower())
    ].copy()
    log(f"  Rows where UTM Medium starts with '{UTM_CAMPAIGN_PREFIX}': {len(filtered)}")

    if filtered.empty:
        return pd.DataFrame(columns=["Shopify Order Name", "Grand Total", "UTM Medium", "Created At"])

    col_map = {c.lower().replace(" ", "").replace("_", ""): c for c in filtered.columns}

    def find_col(*keys):
        for k in keys:
            if k in col_map:
                return col_map[k]
        raise RuntimeError(f"Cannot find column for {keys}. Available: {list(df.columns)}")

    order_col  = find_col("shopifyordername", "ordernumber", "orderid", "merchantorderid")
    total_col  = find_col("grandtotal", "grand_total", "total")
    medium_col = find_col("utmmedium", "utm_medium")
    date_col   = find_col("createdat", "created_at", "orderdate", "date")

    out = filtered[[order_col, total_col, medium_col, date_col]].copy()
    out.columns = ["Shopify Order Name", "Grand Total", "UTM Medium", "Created At"]
    out["Created At"] = out["Created At"].apply(normalise_dt)
    return out.reset_index(drop=True)


# ── Google Sheets ─────────────────────────────────────────────────────────────
def get_or_create_sheet(ss, name: str):
    existing = {ws.title: ws for ws in ss.worksheets()}
    if name in existing:
        return existing[name]
    ws = ss.add_worksheet(title=name, rows=5000, cols=10)
    ws.update([["Shopify Order Name", "Grand Total", "UTM Medium", "Created At"]], "A1")
    log(f"  Created new sheet '{name}'")
    return ws


def reset_sheet(ss, name: str):
    existing = {ws.title: ws for ws in ss.worksheets()}
    if name in existing:
        existing[name].clear()
        existing[name].update([["Shopify Order Name", "Grand Total", "UTM Campaign", "Created At"]], "A1")
        log(f"  Reset sheet '{name}'")


def append_rows(df: pd.DataFrame, reset: bool = False):
    creds = SACredentials.from_service_account_file(str(SERVICE_ACCOUNT), scopes=SHEETS_SCOPES)
    gc = gspread.authorize(creds)
    ss = gc.open_by_key(SPREADSHEET_ID)

    df["_sheet"] = df["Created At"].apply(
        lambda v: sheet_name_for_date(parse_dt(v)) if parse_dt(v) else "Unknown"
    )

    if reset:
        for sname in df["_sheet"].unique():
            reset_sheet(ss, sname)

    for sname, group in df.groupby("_sheet"):
        ws = get_or_create_sheet(ss, sname)
        all_vals = ws.get_all_values()

        existing_ids = set()
        if len(all_vals) > 1:
            for row in all_vals[1:]:
                if row:
                    existing_ids.add(str(row[0]).strip())

        def clean(v):
            import math
            if v is None:
                return ""
            if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
                return ""
            return v

        new_rows = []
        for _, r in group.iterrows():
            oid = str(r["Shopify Order Name"]).strip()
            if oid not in existing_ids:
                new_rows.append([
                    clean(r["Shopify Order Name"]),
                    clean(r["Grand Total"]),
                    clean(r["UTM Medium"]),
                    clean(r["Created At"]),
                ])
                existing_ids.add(oid)

        if new_rows:
            ws.append_rows(new_rows, value_input_option="USER_ENTERED")
            log(f"  -> '{sname}': appended {len(new_rows)} rows (skipped {len(group) - len(new_rows)} duplicates)")
            log(f"  Format: Shopify Order Name | Grand Total | UTM Medium | Created At")
            for row in new_rows[:3]:
                log(f"    {row[0]} | {row[1]} | {row[2]} | {row[3]}")
            if len(new_rows) > 3:
                log(f"    ... and {len(new_rows) - 3} more rows in the same format")
        else:
            log(f"  -> '{sname}': nothing new ({len(group)} already present)")

    df = df.drop(columns=["_sheet"], errors="ignore")


# ── Entry point ───────────────────────────────────────────────────────────────
def main():
    backfill = "--backfill" in sys.argv
    reset    = "--reset"    in sys.argv
    log("=" * 55)
    log(f"VCOM automation started{'  [BACKFILL]' if backfill else ''}{'  [RESET]' if reset else ''}")

    svc = gmail_service()
    msgs = get_report_messages(svc, max_results=30 if backfill else 1)
    if not msgs:
        log("No GoKwik Orders Report emails found.")
        log("=" * 55)
        return

    log(f"Found {len(msgs)} email(s) to process.")
    all_frames = []

    for m in msgs:
        try:
            url = extract_download_url(svc, m["id"])
            df  = process(url)
            if not df.empty:
                all_frames.append(df)
        except Exception as exc:
            log(f"  ERROR on message {m['id']}: {exc}")

    if not all_frames:
        log("No matching rows found in any processed email.")
    else:
        combined = pd.concat(all_frames, ignore_index=True)
        combined = combined.drop_duplicates(subset=["Shopify Order Name"])
        log(f"Total unique rows to write: {len(combined)}")
        append_rows(combined, reset=reset)

    log("Done.")
    log("=" * 55)


if __name__ == "__main__":
    main()
