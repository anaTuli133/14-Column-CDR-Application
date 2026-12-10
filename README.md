# Call Detail Portal / Master Portal

A secure web portal for authorised staff to look up **voice call records, mobile data records, site revenue, SIM activation and deregistration reports, and the active subscriber count**, live from an Oracle Data Warehouse. Sign-in is protected by an **SMS one-time password (OTP)**, and every user sees only the tabs the admin has given them.

> Flask + Oracle web portal for authorised users only.

---

## Features

| Tab | What it does |
|---|---|
| **Voice** | Outgoing and incoming call records for one or many numbers (up to 500 per search), typed, uploaded (`.txt`, `.csv`, `.xlsx`) or dragged in |
| **Data** | Mobile data session records (IMSI, RAT type, IMEI, usage, charge, balance) |
| **Revenue** | Total, voice, data and SMS revenue, month-wise or day-wise, for each site or all sites total. Month-wise all-sites view has an **AVG REV** column |
| **SIM Activation** | Three reports in one tab: **Chnl-Total**, **Zone (DLR) wise** and **DLR wise** (DLR month-wise shows each month as a column) |
| **SIM Dereg** | Deregistrations by channel, as a pivot with a TOTAL column and a Total row |
| **Active Subs** | Live count of subscribers with status Active (result kept for 5 minutes, with a Refresh button) |
| **Admin** | Add or remove users, choose their tabs, make admins, change the main admin number |

Also included:

- SMS OTP sign-in: 4-digit code, valid for 5 minutes, single use, 3 attempts, resend wait and hourly limit
- Per-user tab access, checked live on every request (removing a user works immediately)
- Own calendar that looks the same in every browser (`dd/mm/yyyy`), data available up to yesterday
- Quick ranges on every tab, including **This month** on the month-wise tabs
- Result tools: sorting, pagination, filters, summary cards
- Excel and CSV downloads built on the server, with an info block and a TOTAL row
- Audit log of sign-ins, searches, uploads, downloads and admin actions, with query timing

---

## Screenshots

### Sign-in

<p>
  <img src="screenshots/01-login.png" alt="Sign-in page" width="48%">
  <img src="screenshots/02-otp.png" alt="OTP code step" width="48%">
</p>

### Voice

![Voice](screenshots/03-voice.png)

### Data

![Data](screenshots/04-data.png)

### Revenue

![Revenue](screenshots/05-revenue.png)

Excel download (all sites total also lists the sites that make up the total):

![Revenue Excel](screenshots/06-revenue-excel.png)

### SIM Activation

![Chnl-Total SIM Activation](screenshots/07-sim-activation-chnl-total.png)

![Zone (DLR) wise SIM Activation](screenshots/08-sim-activation-zone.png)

### SIM Dereg

![SIM Dereg](screenshots/09-sim-dereg.png)

### Active Subs

![Active Subs](screenshots/10-active-subs.png)

### Admin

![Admin](screenshots/11-admin.png)

---

## Tech stack

- **Backend:** Python 3, Flask
- **Database:** Oracle (python-oracledb); users stored in SQLite (`users.db`)
- **SMS:** paramiko (SSH) + curl to an SMS gateway
- **Excel:** openpyxl
- **Frontend:** HTML, CSS, plain JavaScript (no external libraries, no internet needed)

---

## Project structure

```
app.py               Flask app: sign-in, tab pages, search/download APIs, admin APIs
config.py            Settings (not in the repo, copy from config.example.py)
config.example.py    Example settings with placeholders
utility.py           Voice, Data and Revenue queries, number/Site ID reading, date checks, AVG REV
reports.py           SIM Activation / SIM Dereg report definitions, pivots, Active Subs
users.py             Users and tab access (SQLite), tab names, main admin
otp.py               OTP creation, checking and limits
sms.py               Sends the OTP SMS
report_export.py     Excel/CSV for SIM reports
revenue_export.py    Excel/CSV for Revenue
templates/           HTML pages (login, search, revenue, report, active, admin)
static/              JavaScript, CSS and logo
screenshots/         Pictures used in this README
requirements.txt     Python packages
```

---

## Getting started

```bash
# 1. Install packages
pip install -r requirements.txt

# 2. Create your settings file
cp config.example.py config.py
#    then edit config.py (database, admin number, SMS gateway)
#    or set the environment variables listed below

# 3. Run
python app.py
```

Open **http://localhost:5162** and sign in with an authorised number.

**Testing without SMS:** set `OTP_CONSOLE_MODE = True` in `config.py`. The OTP code is printed in the terminal instead of being sent.

> OTP codes and sessions are kept in the memory of the running process, so run the portal as a **single process**.

### Configuration

All settings are in `config.py`. Passwords can be kept out of the code with environment variables:

| Variable | Replaces |
|---|---|
| `DB_USER_203`, `DB_PASS_203`, `DB_DSN_203` | Oracle login and address (Voice, Data, Chnl-Total, SIM Dereg) |
| `DB_USER_202`, `DB_PASS_202`, `DB_DSN_202` | Oracle login and address (Revenue, Zone, DLR, Active Subs) |
| `SSH_SMS_HOST`, `SSH_SMS_USER`, `SSH_SMS_PASS` | SSH server used to reach the SMS gateway |
| `SMS_GATEWAY_USER`, `SMS_GATEWAY_PASS` | SMS gateway login |
| `PORTAL_SECRET` | Session key (set a fixed value so users stay signed in after a restart) |

Other useful settings in `config.py`: `ADMIN_NUMBER`, `OTP_LENGTH`, `OTP_TTL_SECONDS`, `OTP_RESEND_SECONDS`, `OTP_MAX_ATTEMPTS`, `OTP_MAX_SENDS_PER_HOUR`, `SESSION_HOURS`, `MAX_ROWS`, `MAX_NUMBERS`, `MAX_SITES`, `MAX_UPLOAD_MB`.

### Users

The main admin is set in `config.py` (`ADMIN_NUMBER`). After the first start, manage users from the **Admin tab** (add users, tick the tabs they can see, make admins). Keep `users.db` when you update the portal.

---

## Security

- Only numbers in the user list can request a code; denied attempts are logged
- OTP: secure random code, expires in 5 minutes, works once, limited attempts, resend wait and hourly limit
- Access is checked live on every request, per tab
- All database values use bind variables (no SQL injection); numbers, Site IDs and dates are validated in the browser and on the server
- Uploads are limited in size and type; searches are limited in rows
- Secrets stay out of the repository (`config.py`, `users.db` and the audit log are in `.gitignore`)

---

## Note

This portal is built for an internal Data Warehouse and SMS gateway, so it needs your own Oracle databases and SMS gateway to run fully. The screenshots are from the working portal.

---

## Author

**Anamika Saha**, BI & Data Platform Engineer
