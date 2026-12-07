# VCOM Daily Orders Automation

Fetches the GoKwik Orders Report email every day, pulls out VCOM orders, and
appends them to the correct monthly sheet in a Google Spreadsheet.

**Columns written:** `Shopify Order Name` | `Grand Total` | `UTM Campaign` | `Created At`

**Sheet routing:** rows are placed in the sheet whose name matches the order date —
`Dec'26`, `Jan'27`, `Feb'27`, etc. Missing sheets are created automatically.

---

## Project structure

```
Vcom Automation/
├── vcom_daily.py          # main script (run daily)
├── authenticate_gmail.py  # one-time Gmail OAuth setup
├── schedule_task.ps1      # register Windows Task Scheduler job
├── requirements.txt       # Python dependencies
├── .gitignore             # keeps credentials out of git
└── credentials/           # NOT committed — add manually after cloning
    ├── service_account.json   # Google Service Account key (Sheets access)
    ├── gmail_oauth.json       # Gmail OAuth2 client secrets
    └── gmail_token.json       # auto-generated after first auth run
```

---

## First-time setup

### 1. Install dependencies

```
pip install -r requirements.txt
```

### 2. Add credentials

Place these files in the `credentials/` folder (they are git-ignored):

| File | Where to get it |
|---|---|
| `service_account.json` | Google Cloud Console → Service Accounts → download JSON key |
| `gmail_oauth.json` | Google Cloud Console → OAuth 2.0 Client IDs → download JSON |

### 3. Share the spreadsheet

Open the Google Spreadsheet, click **Share**, and add the service account email
(found in `service_account.json` under `client_email`) as **Editor**.

### 4. Authenticate Gmail (once)

```
python authenticate_gmail.py
```

A browser window opens. Sign in and allow access.
`credentials/gmail_token.json` is created and refreshed automatically going forward.

### 5. Test a manual run

```
python vcom_daily.py
```

Check `run_log.txt` for output.

### 6. Schedule daily runs

```powershell
.\schedule_task.ps1
```

The task runs every day at **10:00 AM**. To trigger it immediately:

```powershell
Start-ScheduledTask -TaskName "VCOM Daily Orders Report"
```

---

## Backfill

To process the last 30 GoKwik report emails at once:

```
python vcom_daily.py --backfill
```

Duplicate order IDs are skipped automatically, so this is safe to run multiple times.

---

## Configuration

Open `vcom_daily.py` and edit the constants at the top:

| Constant | Default | Purpose |
|---|---|---|
| `UTM_SOURCE_FILTER` | `"VCOM"` | UTM Source value to filter on. Set to `None` to include all orders. |
| `SPREADSHEET_ID` | (set) | Google Sheets ID from the URL. |

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `UTM Source column not found` | GoKwik changed the column name — check `run_log.txt` for the actual column list and update `find_col(...)` in `vcom_daily.py` |
| `0 rows after filter` | The UTM Source value in the report may differ — update `UTM_SOURCE_FILTER` |
| `gspread.exceptions.APIError: 403` | Spreadsheet not shared with the service account email |
| Token expired / browser prompt | Delete `credentials/gmail_token.json` and re-run `authenticate_gmail.py` |
