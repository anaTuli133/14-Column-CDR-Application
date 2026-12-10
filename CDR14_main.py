import oracledb
import pandas as pd

# ==================== ORACLE CONNECTIONS ====================
def get_connection():
    return oracledb.connect(
        user="dwh_user03",
        password="dwh_user_123",
        dsn="192.168.61.204/dwhdb03"
    )

def imei_connection():
    return oracledb.connect(
        user="dwh_user",
        password="dwh_user_123",
        dsn="192.168.61.16:1521/datadb01"
    )

def voice_data_connection():
    # L1_VOICE_TEMP / L1_DATA_TEMP + ZONE_DIM live here (used by Last Call Location)
    return oracledb.connect(
        user="dwh_user",
        password="dwh_user_123",
        dsn="192.168.61.202:1521/dwhdb01"
    )

# ==================== USAGE-TYPE (radio filter) MAP ====================
# Old utils.py e ei filter SQL-er WHERE clause-e boshto (AND M.M01_CALLTYPE = 'MOC' ...).
# Ekhon abar SQL-e ferot niye asha hocche (bind variable diye, injection-safe),
# jate DB theke shudhu dorkari row gula ashe -- age Python/pandas e filter hoto
# bole DB theke shob row (sob call type) tene ana hoto, tai slow hoye jachhilo.
FILTER_MAP = {
    "all":         None,
    "moc":         ["MOC"],
    "mtc":         ["MTC"],
    "moc&mtc":     ["MOC", "MTC"],
    "smsmo":       ["SMSMO"],
    "smsmt":       ["SMSMT"],
    "smsmo&smsmt": ["SMSMO", "SMSMT"],
}


# ==================== BASE SQL (14-col) ====================
BASE_SQL = r"""
SELECT /*+ PARALLEL(M, 16) PARALLEL(Z, 16) */
       TO_CHAR(TO_DATE(M.M07_ANSWERTIMESTAMP, 'YYYYMMDDHH24MISS'), 'DD/MM/YYYY HH24:MI:SS') AS START_TIME,
       'TELETALK'                                                 AS PROVIDERNAME,
       M.M04_MSISDNAPARTY                                         AS APARTY,
       CASE
         WHEN SUBSTR(M05_MSISDNBPARTY,1,3)='880'
           THEN '880' || SUBSTR(M05_MSISDNBPARTY,-10)
         WHEN LENGTH(M05_MSISDNBPARTY)=10
           THEN '880' || M05_MSISDNBPARTY
         ELSE M05_MSISDNBPARTY
       END                                                        AS BPARTY,
       M.M08_CALLDUR                                              AS CALLDURATION,
       M.M01_CALLTYPE                                             AS USAGETYPE,
       Z.TECHNOLOGY                                               AS NETWORKTYPE,
       '470'                                                      AS MCCSTARTA,
       '04'                                                       AS MNCSTARTA,
       Z.LAC                                                      AS LACSTARTA,
       M.M09_LOCATION                                             AS CISTARTA,
       M.M03_IMEI                                                 AS IMEI,
       M.M02_IMSI                                                 AS IMSIA,
       Z.FULL_ADDRESS                                             AS ADDRESS
  FROM L1_MSC M
  JOIN ZONE_DIM Z ON M.M09_LOCATION = REGEXP_REPLACE(Z.CGI, '\.0$', '')
 WHERE M.M07_ANSWERTIMESTAMP >= REPLACE(:start_date,'-','') || REPLACE(:start_time,':','') || '00'
   AND M.M07_ANSWERTIMESTAMP <= REPLACE(:end_date,'-','')   || REPLACE(:end_time,':','')   || '59'
   AND M.PROCESSED_DATE BETWEEN TO_DATE(:start_date,'YYYY-MM-DD') - 1
                             AND TO_DATE(:end_date,'YYYY-MM-DD')   + 1
   AND {filter_col} IN ({placeholders})
   {usage_clause}
 ORDER BY M.M07_ANSWERTIMESTAMP DESC
"""

# ==================== INTERNAL RUNNER ====================

def _run_query(values, start_date, end_date, filter_col, start_time="00:00", end_time="23:59", usage_filter="all"):
    if isinstance(values, str):
        values = [values]
    # duplicate/blank bad, order thik rakha
    values = list(dict.fromkeys(v.strip() for v in values if v and v.strip()))
    if not values:
        raise ValueError("No values provided")

    usage_clause = ""
    usage_binds = {}
    usage_types = FILTER_MAP.get(usage_filter)
    if usage_types:
        u_placeholders = ", ".join([f":u{i}" for i in range(len(usage_types))])
        usage_clause = f"AND M.M01_CALLTYPE IN ({u_placeholders})"
        for i, u in enumerate(usage_types):
            usage_binds[f"u{i}"] = u

    # Oracle IN-list max 1000 -- tai 500 kore chunk kore query cholano hoy
    CHUNK = 500
    frames = []

    conn = get_connection()
    try:
        cur = conn.cursor()
        for start in range(0, len(values), CHUNK):
            chunk = values[start:start + CHUNK]
            placeholders = ", ".join([f":val{i}" for i in range(len(chunk))])
            binds = {
                "start_date": start_date,
                "end_date": end_date,
                "start_time": start_time,
                "end_time": end_time,
                **usage_binds,
            }
            for i, v in enumerate(chunk):
                binds[f"val{i}"] = v
            sql = BASE_SQL.format(filter_col=filter_col, placeholders=placeholders, usage_clause=usage_clause)
            cur.execute(sql, binds)
            cols = [c[0] for c in cur.description]
            frames.append(pd.DataFrame(cur.fetchall(), columns=cols))
        cur.close()
    finally:
        conn.close()

    if len(frames) == 1:
        return frames[0]
    return pd.concat(frames, ignore_index=True)


# ==================== PUBLIC FUNCTIONS ====================

def fetch_14column_cdr(msisdns, start_date, end_date, start_time="00:00", end_time="23:59", usage_filter="all"):
    df = _run_query(msisdns, start_date, end_date,
                    filter_col="M.M04_MSISDNAPARTY",
                    start_time=start_time, end_time=end_time,
                    usage_filter=usage_filter)
    if not df.empty and "IMEI" in df.columns:
        df["IMEI"] = resolve_imeis_via_luhn_table(df["IMEI"])
    return df

def fetch_cgi_cdr(cgis, start_date, end_date, start_time="00:00", end_time="23:59", usage_filter="all"):
    return _run_query(cgis, start_date, end_date, 
                      filter_col="M.M09_LOCATION", 
                      start_time=start_time, end_time=end_time,
                      usage_filter=usage_filter)


def fetch_foreign_cdr(msisdns, start_date, end_date, start_time="00:00", end_time="23:59"):
    # Old utils.py-te eta always MOC/MTC-e fixed thakto (radio button chilo na),
    # tai eikhaneo shei fixed filter hardcode kore SQL-e disi -- age eta kono
    # filter chara-i shob USAGETYPE tene anto (behavior change chilo, ekhon fix).
    return _run_query(msisdns, start_date, end_date, 
                      filter_col="M.M05_MSISDNBPARTY", 
                      start_time=start_time, end_time=end_time,
                      usage_filter="moc&mtc")


def fetch_lac_cell_cdr(lac, cell, start_date, end_date, start_time="00:00", end_time="23:59"):
    cgi = f"47004{str(lac).strip().zfill(5)}{str(cell).strip().zfill(5)}"
    return fetch_cgi_cdr([cgi], start_date, end_date, start_time, end_time, usage_filter="all")


# ==================== RETAILER LOCATION (alag SQL) ====================
def fetch_retailer_cdr(msisdn, start_date, end_date, start_time="00:00", end_time="23:59"):
    """
    Retailer location — Fixed DPY-4010 & Time Filter Issues
    """
    SQL = r"""
    SELECT /*+ PARALLEL(M, 16) PARALLEL(Z, 16) */
           TO_CHAR(TO_DATE(M.M07_ANSWERTIMESTAMP, 'YYYYMMDDHH24MISS'), 'DD/MM/YYYY HH24:MI:SS') AS "Date",
           M.M04_MSISDNAPARTY                                       AS "Retailer Number",
           Z.SITE_ID                                                AS "SITE_ID",
           Z.SITE_NAME                                              AS "SITE_NAME",
           Z.FULL_ADDRESS                                           AS "Address"
      FROM L1_MSC M
      JOIN ZONE_DIM Z ON M.M09_LOCATION = REGEXP_REPLACE(Z.CGI, '\.0$', '')
     WHERE M.M04_MSISDNAPARTY = :msisdn
       AND M.M07_ANSWERTIMESTAMP >= REPLACE(:start_date,'-','') || REPLACE(:start_time,':','') || '00'
       AND M.M07_ANSWERTIMESTAMP <= REPLACE(:end_date,'-','')   || REPLACE(:end_time,':','')   || '59'
       AND M.PROCESSED_DATE BETWEEN TO_DATE(:start_date, 'YYYY-MM-DD') - 1
                                AND TO_DATE(:end_date,   'YYYY-MM-DD') + 1
     ORDER BY M.M07_ANSWERTIMESTAMP DESC
    """
    
    binds = {
        "msisdn":     msisdn,
        "start_date": start_date,
        "end_date":   end_date,
        "start_time": start_time, 
        "end_time":   end_time    
    }

    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(SQL, binds)
        cols = [c[0] for c in cur.description]
        rows = cur.fetchall()
        return pd.DataFrame(rows, columns=cols)
    except Exception as e:
        print(f"Error: {e}")
        return pd.DataFrame()
    finally:
        cur.close()
        conn.close()

# ========================= MSISDN <--> IMEI ==============================

def fetch_msisdn_to_imei(msisdns):
    """
    Single MSISDN (str) ba batch (list) -- dutoi support kore.
    IMEI_TRIPLET table-e MSISDN-er jotogula real historical row ache, shob-i dekhabe.
    IMEI_TRIPLET.DATE_KEY ekta DATE_DIM surrogate key (raw number, e.g. 4632),
    tai DATE_DIM-er sathe join kore actual readable date (DATE_VALUE) ana hocche.
    Oracle IN-list max 1000 -- tai 500 kore chunk kore query cholano hoy.
    """
    if isinstance(msisdns, str):
        msisdns = [msisdns]
    # duplicate bad, order thik rakha
    msisdns = list(dict.fromkeys(m.strip() for m in msisdns if m and m.strip()))
    if not msisdns:
        return pd.DataFrame()

    CHUNK = 500
    frames = []

    conn = imei_connection()
    try:
        cur = conn.cursor()
        for i in range(0, len(msisdns), CHUNK):
            chunk = msisdns[i:i + CHUNK]
            placeholders = ", ".join(f":m{j}" for j in range(len(chunk)))
            sql = f"""
            SELECT T.DATE_KEY,
                   TO_CHAR(D.DATE_VALUE, 'DD/MM/YYYY') AS DATE_VALUE,
                   T.MSISDN, T.IMEI, T.IMSI
            FROM IMEI_TRIPLET T
            JOIN DATE_DIM D ON D.DATE_KEY = T.DATE_KEY
            WHERE T.MSISDN IN ({placeholders})
            """
            binds = {f"m{j}": v for j, v in enumerate(chunk)}
            cur.execute(sql, binds)
            cols = [c[0] for c in cur.description]
            frames.append(pd.DataFrame(cur.fetchall(), columns=cols))
        cur.close()
    except Exception as e:
        print(f"Error: {e}")
        return pd.DataFrame()
    finally:
        conn.close()

    df = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    if not df.empty:
        df["_d"] = pd.to_datetime(df["DATE_VALUE"], format="%d/%m/%Y", errors="coerce")
        df = df.sort_values(["MSISDN", "_d"], ascending=[True, False]).drop(columns="_d").reset_index(drop=True)
    return df

#-------------------------------------------------------------------------------------------

def fetch_imei_to_msisdn(imei):
    """
    Start/End date field bad deya hoise -- ekhon IMEI_TRIPLET table-e IMEI-er
    jotogula real historical row ache, shob-i dekhabe.
    DATE_DIM join kore raw DATE_KEY-r bodole actual date dekhano hocche.
    """
    TAB_SQL = """
    SELECT T.DATE_KEY,
           TO_CHAR(D.DATE_VALUE, 'DD/MM/YYYY') AS DATE_VALUE,
           T.MSISDN, T.IMEI, T.IMSI
    FROM IMEI_TRIPLET T
    JOIN DATE_DIM D ON D.DATE_KEY = T.DATE_KEY
    WHERE T.IMEI = :imei
    ORDER BY D.DATE_VALUE DESC
    """

    binds = {
        "imei":     imei
    }

    conn = imei_connection()
    try:
        cur = conn.cursor()
        cur.execute(TAB_SQL, binds)
        cols = [c[0] for c in cur.description]
        rows = cur.fetchall()
        return pd.DataFrame(rows, columns=cols)
    except Exception as e:
        print(f"Error: {e}")
        return pd.DataFrame()
    finally:
        cur.close()
        conn.close()

#========================= IMEI VALIDATION (Luhn) =========================================

def luhn_check_digit(body14):
    """
    Standard IMEI Luhn check-digit calculation.
    body14: the first 14 digits of the IMEI (TAC + serial number), as a string.
    Returns the correct 15th (check) digit as an int.
    """
    digits = [int(d) for d in body14]
    total = 0
    for i, d in enumerate(reversed(digits)):
        if i % 2 == 0:          # every other digit, starting from the rightmost
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return (10 - (total % 10)) % 10


def normalize_imei_luhn(imei):
    """
    Take a raw IMEI (14 or 15 digits, possibly with spaces/dashes) and return
    the Luhn-valid 15-digit IMEI (TAC + serial + correct check digit).
    """
    digits = "".join(ch for ch in str(imei) if ch.isdigit())
    if len(digits) < 14:
        raise ValueError("IMEI must have at least 14 digits")

    body = digits[:14]
    check_digit = luhn_check_digit(body)
    return body + str(check_digit)


def fetch_imei_validation(imei):
    """
    Validate/convert the entered IMEI using the Luhn algorithm, then cross-check
    the corrected (TAC + serial) IMEI against IMEI_TRIPLET_LUHN to bring back the
    verified, correct IMEI along with its associated MSISDN / IMSI.
    """
    corrected_imei = normalize_imei_luhn(imei)
    body14 = corrected_imei[:14]

    TAB_SQL = """
    SELECT DATE_KEY, MSISDN, IMEI, IMSI
    FROM IMEI_TRIPLET_LUHN
    WHERE SUBSTR(IMEI, 1, 14) = :body
    ORDER BY DATE_KEY DESC
    """

    conn = imei_connection()
    try:
        cur = conn.cursor()
        cur.execute(TAB_SQL, {"body": body14})
        cols = [c[0] for c in cur.description]
        rows = cur.fetchall()
        df = pd.DataFrame(rows, columns=cols)
    except Exception as e:
        print(f"Error: {e}")
        df = pd.DataFrame(columns=["DATE_KEY", "MSISDN", "IMEI", "IMSI"])
    finally:
        cur.close()
        conn.close()

    if df.empty:
        # Still show the Luhn-corrected IMEI even if no matching record was found
        df = pd.DataFrame([{"DATE_KEY": None, "MSISDN": None, "IMEI": None, "IMSI": None}])

    df.insert(0, "ENTERED_IMEI", imei)
    df.insert(1, "LUHN_VALID_IMEI", corrected_imei)
    return df

def resolve_imeis_via_luhn_table(raw_imeis):
    """
    Given an iterable/Series of raw IMEIs (e.g. straight off L1_MSC, which can
    have a corrupted/incorrect check digit), look each one up in
    IMEI_TRIPLET_LUHN (matched on the first 14 digits: TAC + serial) and
    return a list of the Luhn-verified IMEI for each input value, in the
    same order. If a given IMEI's TAC+serial has no match in the table, it
    falls back to a locally Luhn-computed correction so the column is never
    left showing a bad checksum.
    """
    raw_list = list(raw_imeis)

    # Map each raw value -> its 14-digit body (TAC + serial), skipping bad values
    body_map = {}
    for raw in raw_list:
        digits = "".join(ch for ch in str(raw) if ch.isdigit())
        if len(digits) >= 14:
            body_map[raw] = digits[:14]

    unique_bodies = sorted(set(body_map.values()))

    # body14 -> verified IMEI, looked up from IMEI_TRIPLET_LUHN
    verified = {}
    if unique_bodies:
        try:
            conn = imei_connection()
            cur = conn.cursor()
            CHUNK = 900  # stay comfortably under Oracle's 1000-item IN-list limit
            for i in range(0, len(unique_bodies), CHUNK):
                chunk = unique_bodies[i:i + CHUNK]
                placeholders = ", ".join([f":b{j}" for j in range(len(chunk))])
                sql = f"""
                    SELECT DISTINCT SUBSTR(IMEI, 1, 14) AS BODY14, IMEI
                    FROM IMEI_TRIPLET_LUHN
                    WHERE SUBSTR(IMEI, 1, 14) IN ({placeholders})
                """
                binds = {f"b{j}": b for j, b in enumerate(chunk)}
                cur.execute(sql, binds)
                for body14, imei in cur.fetchall():
                    verified.setdefault(body14, imei)
        except Exception as e:
            print(f"Error: {e}")
        finally:
            try:
                cur.close()
                conn.close()
            except Exception:
                pass

    # Build the final per-row corrected IMEI list, preserving original order
    corrected = []
    for raw in raw_list:
        body14 = body_map.get(raw)
        if body14 is None:
            corrected.append(raw)  # not enough digits to resolve, leave as-is
            continue
        if body14 in verified:
            corrected.append(verified[body14])
        else:
            # No match in IMEI_TRIPLET_LUHN - fall back to a local Luhn fix
            corrected.append(body14 + str(luhn_check_digit(body14)))

    return corrected




def fetch_last_voice_location(msisdn):
    """
    Last (most recent) voice-call cell location for the given MSISDN,
    based on L1_VOICE_TEMP joined to ZONE_DIM.
    """
    SQL = """
    SELECT z.SITE_ID,

           TO_CHAR(
             TO_DATE(p.V387_CHARGINGTIME, 'YYYYMMDDHH24MISS') + (6/24),
             'DD-MON-YYYY'
           ) AS "DATE",

           TO_CHAR(
             TO_DATE(p.V387_CHARGINGTIME, 'YYYYMMDDHH24MISS') + (6/24),
             'HH:MI:SS AM'
           ) AS "TIME",

           p.V372_CALLINGPARTYNUMBER   AS CALLING_NUMBER,
           p.V373_CALLEDPARTYNUMBER    AS CALLED_NUMBER,
           CASE p.V378_SERVICEFLOW
             WHEN '1' THEN 'MOC'
             WHEN '2' THEN 'MTC'
             ELSE p.V378_SERVICEFLOW
           END                         AS SERVICE_FLOW,

           z.SITE_NAME,
           z.LONGITUDE,
           z.LATITUDE,
           z.CELL_CODE,
           z.CGI,
           z.LAC,
           z.CI,
           z.CELL_NAME,
           z.FULL_ADDRESS,
           z.SHOW_ADDRESS,
           z.UPAZILA,
           z.DISTRICT,
           z.DIVISION,
           z.TECHNOLOGY,
           z.COUNTRY,
           z.MONTH_KEY

    FROM   L1_VOICE_TEMP p
    JOIN   ZONE_DIM z
           ON z.CGI =
              CASE
                WHEN p.V378_SERVICEFLOW = '2'
                     THEN p.V383_CALLEDCELLID
                ELSE p.V381_CALLINGCELLID
              END

    WHERE  p.V22_PRI_IDENTITY = :msisdn

    ORDER BY TO_DATE(p.V387_CHARGINGTIME,'YYYYMMDDHH24MISS') DESC
    FETCH FIRST 1 ROW ONLY
    """

    conn = voice_data_connection()
    try:
        cur = conn.cursor()
        cur.execute(SQL, {"msisdn": msisdn})
        cols = [c[0] for c in cur.description]
        rows = cur.fetchall()
        return pd.DataFrame(rows, columns=cols)
    except Exception as e:
        print(f"Error: {e}")
        return pd.DataFrame()
    finally:
        cur.close()
        conn.close()


def fetch_last_data_location(msisdn):
    """
    Last (most recent) data-session cell location for the given MSISDN,
    based on L1_DATA_TEMP joined to ZONE_DIM.
    """
    SQL = """
    SELECT z.SITE_ID,

           TO_CHAR(
             TO_DATE(p.G380_TIMESTAMPOFSGSN, 'YYYYMMDDHH24MISS') + (6/24),
             'DD-MON-YYYY'
           ) AS "DATE",

           TO_CHAR(
             TO_DATE(p.G380_TIMESTAMPOFSGSN, 'YYYYMMDDHH24MISS') + (6/24),
             'HH:MI:SS AM'
           ) AS "TIME",

           p.G22_PRI_IDENTITY          AS MSISDN,

           z.SITE_NAME,
           z.LONGITUDE,
           z.LATITUDE,
           z.CELL_CODE,
           z.CGI,
           z.LAC,
           z.CI,
           z.CELL_NAME,
           z.FULL_ADDRESS,
           z.SHOW_ADDRESS,
           z.UPAZILA,
           z.DISTRICT,
           z.DIVISION,
           z.TECHNOLOGY,
           z.COUNTRY,
           z.MONTH_KEY

    FROM   L1_DATA_TEMP p
    JOIN   ZONE_DIM z
           ON z.CGI =
              CASE
                WHEN LENGTH(p.G379_CALLINGCELLID) = 30
                     THEN SUBSTR(p.G379_CALLINGCELLID, -15)
                ELSE p.G379_CALLINGCELLID
              END

    WHERE  p.G22_PRI_IDENTITY = :msisdn

    ORDER BY TO_DATE(p.G380_TIMESTAMPOFSGSN,'YYYYMMDDHH24MISS') DESC
    FETCH FIRST 1 ROW ONLY
    """

    conn = voice_data_connection()
    try:
        cur = conn.cursor()
        cur.execute(SQL, {"msisdn": msisdn})
        cols = [c[0] for c in cur.description]
        rows = cur.fetchall()
        return pd.DataFrame(rows, columns=cols)
    except Exception as e:
        print(f"Error: {e}")
        return pd.DataFrame()
    finally:
        cur.close()
        conn.close()


def fetch_last_call_location(msisdn):
    """
    Returns (voice_df, data_df) - the last known voice location and the
    last known data location for the given MSISDN.
    """
    voice_df = fetch_last_voice_location(msisdn)
    data_df = fetch_last_data_location(msisdn)
    return voice_df, data_df

#================================== Date Fromatting =======================================

def clean_date(value):
    if not value or str(value).strip() == "":
        return None
    try:
        return pd.to_datetime(value)
    except Exception:
        return None

def safe_date_range(start_date, end_date):
    if not start_date or not end_date:
        raise ValueError("Start and end date are required")

    start = pd.to_datetime(start_date, errors='coerce')
    end = pd.to_datetime(end_date, errors='coerce')

    if pd.isna(start) or pd.isna(end):
        raise ValueError("Invalid date format")

    return pd.date_range(start=start, end=end)

def expand_by_date(df, start_date, end_date):
    if df.empty:
        return df

    date_range = safe_date_range(start_date, end_date)[::-1]

    expanded_rows = []

    for _, row in df.iterrows():
        for d in date_range:
            expanded_rows.append({
                "DATE_VALUE": d.strftime("%d/%m/%Y"),
                "MSISDN": row["MSISDN"],
                "IMEI": row["IMEI"],
                "IMSI": row["IMSI"]
            })

    return pd.DataFrame(expanded_rows)