# CDR14 Column App (Time Based) - Call Detail Record Portal

A Flask web app for searching telecom CDR (Call Detail Record) data from an Oracle database. Every search page has a date + time range filter, results are shown in a table, and can be downloaded as CSV.

## Table of Contents

- [Features](#features)
- [Screenshots](#screenshots)
- [Tech Stack](#tech-stack)
- [Project Structure](#project-structure)
- [Installation](#installation)
- [Configuration](#configuration)
- [Run](#run)
- [Routes](#routes)
- [Output Columns](#output-columns)
- [Usage Notes](#usage-notes)

## Features

- **14 Column CDR** - search by MSISDN (A-Party), single number or batch `.txt` upload
- **Foreign Number CDR** - search by MSISDN (B-Party), single number or batch `.txt` upload
- **CGI MSISDN CDR** - search by CGI, single or batch `.txt` upload
- **LAC / CELL CDR** - search by LAC and CELL
- **MSISDN to IMEI** - find IMEIs used by an MSISDN (single or batch)
- **IMEI to MSISDN** - find MSISDNs that used an IMEI
- **IMEI Validation** - validate an IMEI number
- **Retailer Location** - site ID, site name and address for a retailer number
- **Last Call Location** - last known call location of an MSISDN
- Date + time range filter (start date/time and end date/time)
- Usage type filter (All, MOC & MTC, MOC, MTC, SMSMO & SMSMT, SMSMO, SMSMT)
- CSV download

## Screenshots

### 14 Column CDR (A Party Search)

Search by MSISDN (format `88015XXXXXXXX`) or upload a batch `.txt` file. Choose a start/end date and time, then pick a usage type filter.

![14 Column CDR](screenshots/14_column_cdr.png)

### IMEI Validation

Enter an IMEI and validate it.

![IMEI Validation](screenshots/imei_validation.png)

### MSISDN to IMEI

Enter an MSISDN, or upload a batch `.txt` file, to get the IMEI list.

![MSISDN to IMEI](screenshots/msisdn_to_imei.png)

### IMEI to MSISDN

Enter an IMEI to find the MSISDNs linked to it.

![IMEI to MSISDN](screenshots/imei_to_msisdn.png)

### LAC / CELL CDR

Search CDR by LAC and CELL within a date and time range.

![LAC CELL CDR](screenshots/lac_cell_cdr.png)

### Foreign Number CDR (B Party Search)

Search by B-Party MSISDN, single or batch upload, within a date and time range.

![Foreign Number CDR](screenshots/foreign_number_cdr.png)

### CGI MSISDN CDR

Search by CGI (single or batch `.txt` upload) with date, time and usage type filters.

![CGI MSISDN CDR](screenshots/cgi_msisdn_cdr.png)

### Retailer Location Card

Enter a retailer MSISDN and a date/time range to get the site ID, site name and address.

![Retailer Location](screenshots/retailer_location.png)

### Last Call Location

Enter an MSISDN to see its last call location.

![Last Call Location](screenshots/last_call_location.png)

## Tech Stack

Python, Flask, Oracle (python-oracledb), Pandas, HTML/CSS/JS

## Project Structure

```
CDR14ColumnAppTime/
├── app.py                  # Flask routes
├── CDR14_main.py           # Oracle connections and SQL queries
├── msisdn_time.bat         # Windows launcher
├── requirements.txt
├── .env.example
├── templates/              # HTML pages (one per search page)
├── static/                 # Logo and assets
├── screenshots/            # UI screenshots used in this README
└── Tests/                  # Connection, database and CDR fetch tests
```

## Installation

```bash
git clone https://github.com/<your-username>/CDR14ColumnAppTime.git
cd CDR14ColumnAppTime

python -m venv venv
venv\Scripts\activate        # Windows
source venv/bin/activate     # Linux / macOS

pip install -r requirements.txt
```

`requirements.txt`:

```
flask
oracledb
pandas
python-dotenv
```

## Configuration

Copy `.env.example` to `.env` and fill in your database details:

```env
DWH_USER=your_user
DWH_PASSWORD=your_password
DWH_DSN=host:port/service_name

IMEI_USER=your_user
IMEI_PASSWORD=your_password
IMEI_DSN=host:port/service_name

FLASK_PORT=10001
```

> Never commit your real `.env` file. Keep it in `.gitignore`.

## Run

```bash
python app.py
```

Open http://localhost:10001 in your browser.

On Windows you can also double-click `msisdn_time.bat`.

## Routes

| Route | Description |
|-------|-------------|
| `/` or `/14_column_cdr` | 14 Column CDR (A-Party) |
| `/imei_validation` | IMEI validation |
| `/msisdn_to_imei` | MSISDN to IMEI |
| `/imei_to_msisdn` | IMEI to MSISDN |
| `/lac_cell_cdr` | LAC + CELL based CDR |
| `/foreign_number_cdr` | Foreign / B-Party CDR |
| `/cgi_msisdn_cdr` | CGI based CDR |
| `/retailer_location` | Retailer location |
| `/last_call_location` | Last call location |
| `/download_csv` | Download last result as CSV |

## Output Columns

```
START_TIME, PROVIDERNAME, APARTY, BPARTY, CALLDURATION, USAGETYPE,
NETWORKTYPE, MCCSTARTA, MNCSTARTA, LACSTARTA, CISTARTA, IMEI, IMSIA, ADDRESS
```

## Usage Notes

- Set start time `00:00` and end time `23:59` to cover a full day.
- MSISDN format is `88015XXXXXXXX`.
- Batch file should be a plain `.txt` with one value per line.
- LAC and CELL are zero-padded automatically to build the CGI: `470 + 04 + LAC(5) + CELL(5)`.
- Large date ranges can be slow. Split them into smaller ranges.
