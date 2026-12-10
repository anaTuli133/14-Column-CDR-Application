from flask import Flask, render_template, request, send_file
import io
import pandas as pd
from CDR14_main import (
    fetch_14column_cdr,
    fetch_msisdn_to_imei,
    fetch_imei_to_msisdn,
    fetch_lac_cell_cdr,
    fetch_cgi_cdr,
    fetch_foreign_cdr,
    fetch_retailer_cdr,
    fetch_imei_validation,
    fetch_last_call_location,
)

app = Flask(__name__)

latest_df = None
latest_filename = None

# NOTE: usage-type (MOC/MTC/SMS) filtering ekhon r pandas-e hocche na -- eta
# CDR14_main.py-r SQL-e (bind variable diye) hocche, jate DB theke shudhu
# dorkari row-i ashe. Age pura data tene ene pandas-e filter kora hoto,
# ei karone response slow hoye jachhilo boro date-range er khetre.


# ==================== HELPER: Build filename ====================
def make_filename(prefix, identifier, start_date, start_time, end_date, end_time):
    st = start_time.replace(":", "")
    et = end_time.replace(":", "")
    return f"{prefix}_{identifier}_{start_date}_{st}_{end_date}_{et}.csv"

def make_filenameNT(prefix, identifier, start_date, end_date):
    return f"{prefix}_{identifier}_{start_date}_{end_date}.csv"

# ==================== HELPER: Save + render table ====================
def render_result(df, prefix, identifier, start_date, start_time, end_date, end_time):
    global latest_df, latest_filename
    if df.empty:
        return "<p>No records found.</p>"
    if "LACSTARTA" in df.columns:
        df["LACSTARTA"] = pd.to_numeric(df["LACSTARTA"], errors="coerce").astype("Int64")
    latest_df = df
    latest_filename = make_filename(prefix, identifier, start_date, start_time, end_date, end_time)
    return df.to_html(index=False, classes="data-table")

def render_resultNT(df, prefix, identifier, start_date, end_date):
    global latest_df, latest_filename
    if df.empty:
        return "<p>No records found.</p>"
    if "LACSTARTA" in df.columns:
        df["LACSTARTA"] = pd.to_numeric(df["LACSTARTA"], errors="coerce").astype("Int64")
    latest_df = df
    latest_filename = make_filenameNT(prefix, identifier, start_date, end_date)
    return df.to_html(index=False, classes="data-table")

# ==================== HELPER: single + batch .txt MSISDN/ID collect ====================
def collect_values(single_field, file_field):
    """Text field + uploaded .txt (ek line-e ek ta) dutoi merge kore list ferot dey."""
    values = []
    single = request.form.get(single_field, "").strip()
    if single:
        values.append(single)
    f = request.files.get(file_field)
    if f and f.filename:
        content = f.read().decode("utf-8-sig", errors="ignore")
        values += [line.strip() for line in content.splitlines() if line.strip()]
    return values

def batch_label(values):
    return values[0] if len(values) == 1 else f"batch{len(values)}"

# ==================== 14 COLUMN CDR (A-Party) ====================
@app.route("/", methods=["GET", "POST"])
@app.route("/14_column_cdr", methods=["GET", "POST"])
def cdr_14col():
    table_html = None
    selected_filter = request.form.get("filter", "all")

    if request.method == "POST":
        msisdns    = collect_values("MSISDN", "msisdn_batch_file")
        start_date = request.form.get("start_date", "")
        start_time = request.form.get("start_time", "00:00")
        end_date   = request.form.get("end_date", "")
        end_time   = request.form.get("end_time", "23:59")

        if not msisdns:
            table_html = "<p style='color:red'>Please enter MSISDN or upload a batch file.</p>"
        else:
            try:
                df = fetch_14column_cdr(msisdns, start_date, end_date, start_time, end_time,
                                        usage_filter=selected_filter)
                table_html = render_result(df, "14COL", batch_label(msisdns),
                                           start_date, start_time, end_date, end_time)
            except Exception as e:
                table_html = f"<p style='color:red'>Error: {e}</p>"

    return render_template("CDR14_14column.html",
                           table=table_html, selected_filter=selected_filter)


# ==================== CGI MSISDN CDR ====================
@app.route("/cgi_msisdn_cdr", methods=["GET", "POST"])
def cgi_msisdn_cdr():
    table_html = None
    selected_filter = request.form.get("filter", "all")

    if request.method == "POST":
        cgis = []
        single_cgi = request.form.get("CGI", "").strip()
        if single_cgi:
            cgis.append(single_cgi)

        batch_file = request.files.get("cgi_batch_file")
        if batch_file and batch_file.filename:
            content = batch_file.read().decode()
            cgis += [line.strip() for line in content.splitlines() if line.strip()]

        start_date = request.form.get("start_date", "")
        start_time = request.form.get("start_time", "00:00")
        end_date   = request.form.get("end_date", "")
        end_time   = request.form.get("end_time", "23:59")

        if not cgis:
            table_html = "<p style='color:red'>Please enter or upload a CGI.</p>"
        else:
            try:
                df = fetch_cgi_cdr(cgis, start_date, end_date, start_time, end_time,
                                   usage_filter=selected_filter)
                table_html = render_result(df, "CGI", cgis[0],
                                           start_date, start_time, end_date, end_time)
            except Exception as e:
                table_html = f"<p style='color:red'>Error: {e}</p>"

    return render_template("CDR14_CGI.html",
                           table=table_html, selected_filter=selected_filter)


# ==================== LAC CELL CDR ====================
@app.route("/lac_cell_cdr", methods=["GET", "POST"])
def lac_cell():
    table_html = None

    if request.method == "POST":
        lac        = request.form.get("LAC", "").strip()
        cell       = request.form.get("CELL", "").strip()
        start_date = request.form.get("start_date", "")
        start_time = request.form.get("start_time", "00:00")
        end_date   = request.form.get("end_date", "")
        end_time   = request.form.get("end_time", "23:59")

        if not all([lac, cell, start_date, end_date]):
            table_html = "<p style='color:red'>Please fill all fields.</p>"
        else:
            try:
                df = fetch_lac_cell_cdr(lac, cell, start_date, end_date, start_time, end_time)
                table_html = render_result(df, "LACCELL", f"{lac}_{cell}",
                                           start_date, start_time, end_date, end_time)
            except Exception as e:
                table_html = f"<p style='color:red'>Error: {e}</p>"

    return render_template("CDR14_lac_cell.html", table=table_html)


# ==================== FOREIGN NUMBER CDR (B-Party) ====================
@app.route("/foreign_number_cdr", methods=["GET", "POST"])
def foreign_number_cdr():
    table_html = None

    if request.method == "POST":
        msisdns    = collect_values("MSISDN", "msisdn_batch_file")
        start_date = request.form.get("start_date", "")
        start_time = request.form.get("start_time", "00:00")
        end_date   = request.form.get("end_date", "")
        end_time   = request.form.get("end_time", "23:59")

        if not msisdns:
            table_html = "<p style='color:red'>Please enter MSISDN or upload a batch file.</p>"
        else:
            try:
                df = fetch_foreign_cdr(msisdns, start_date, end_date, start_time, end_time)
                table_html = render_result(df, "FOREIGN", batch_label(msisdns),
                                           start_date, start_time, end_date, end_time)
            except Exception as e:
                table_html = f"<p style='color:red'>Error: {e}</p>"

    return render_template("CDR14_foreign_number.html", table=table_html)


# ==================== RETAILER LOCATION ====================
@app.route("/retailer_location", methods=["GET", "POST"])
def retailer_location():
    table_html = None

    if request.method == "POST":
        msisdn     = request.form.get("MSISDN", "").strip()
        start_date = request.form.get("start_date", "")
        start_time = request.form.get("start_time", "00:00")
        end_date   = request.form.get("end_date", "")
        end_time   = request.form.get("end_time", "23:59")

        if not msisdn:
            table_html = "<p style='color:red'>Please enter MSISDN.</p>"
        else:
            try:
                # fetch_retailer_cdr single msisdn string নেয়, list না
                df = fetch_retailer_cdr(msisdn, start_date, end_date, start_time, end_time)
                table_html = render_result(df, "RETAILER", msisdn,
                                           start_date, start_time, end_date, end_time)
            except Exception as e:
                table_html = f"<p style='color:red'>Error: {e}</p>"

    return render_template("CDR14_retailer_location.html", table=table_html)


# # ==================== MSISDN <-> IMEI ====================

@app.route("/msisdn_to_imei", methods=["GET", "POST"])
def msisdn_to_imei():
    table_html = None

    if request.method == "POST":
        msisdns = []
        single = request.form.get("MSISDN", "").strip()
        if single:
            msisdns.append(single)

        # Batch .txt upload (ek line-e ek MSISDN)
        batch_file = request.files.get("msisdn_batch_file")
        if batch_file and batch_file.filename:
            content = batch_file.read().decode("utf-8-sig", errors="ignore")
            msisdns += [line.strip() for line in content.splitlines() if line.strip()]

        if not msisdns:
            table_html = "<p style='color:red'>Enter MSISDN or upload a batch file</p>"
        else:
            try:
                df = fetch_msisdn_to_imei(msisdns)
                label = msisdns[0] if len(msisdns) == 1 else f"batch{len(msisdns)}"
                table_html = render_resultNT(df, "MSISDN_IMEI", label, "ALL", "ALL")
            except Exception as e:
                table_html = f"<p style='color:red'>Error: {e}</p>"
    return render_template("CDR14_msisdn_to_imei.html", table=table_html)

#----------------------------------------------------------------------------------------------

@app.route("/imei_to_msisdn", methods=["GET", "POST"])
def imei_to_msisdn():
    table_html = None

    if request.method == "POST":
        imei = request.form.get("IMEI", "").strip()

        if not imei:
            table_html = "<p style='color:red'>Enter IMEI</p>"
        else:
            try:
                # Start/End date field ekhon nai -- IMEI_TRIPLET table-e IMEI-er
                # jotodin-er real record ache (DATE_KEY diye), shob-i dekhabe.
                df = fetch_imei_to_msisdn(imei)
                table_html = render_resultNT(
                    df, "IMEI_MSISDN", imei,
                    "ALL", "ALL"
                )
            except Exception as e:
                table_html = f"<p style='color:red'>Error: {e}</p>"
    return render_template("CDR14_imei_to_msisdn.html", table=table_html)

# ==================== IMEI VALIDATION (Luhn) ====================
@app.route("/imei_validation", methods=["GET", "POST"])
def imei_validation():
    table_html = None

    if request.method == "POST":
        imei = request.form.get("IMEI", "").strip()

        if not imei:
            table_html = "<p style='color:red'>Enter IMEI</p>"
        else:
            try:
                global latest_df, latest_filename
                df = fetch_imei_validation(imei)
                latest_df = df
                latest_filename = f"IMEI_VALIDATION_{imei}.csv"
                table_html = df.to_html(index=False, classes="data-table")
            except Exception as e:
                table_html = f"<p style='color:red'>Error: {e}</p>"

    return render_template("CDR14_imei_validation.html", table=table_html)


# ==================== LAST CALL LOCATION (Voice + Data) ====================
@app.route("/last_call_location", methods=["GET", "POST"])
def last_call_location():
    global latest_df, latest_filename
    voice_table = None
    data_table = None
    has_result = False

    if request.method == "POST":
        msisdn = request.form.get("MSISDN", "").strip()

        if not msisdn:
            voice_table = "<p style='color:red'>Please enter MSISDN.</p>"
        else:
            try:
                voice_df, data_df = fetch_last_call_location(msisdn)

                voice_table = (voice_df.to_html(index=False, classes="data-table")
                               if not voice_df.empty else "<p>No voice location found.</p>")
                data_table = (data_df.to_html(index=False, classes="data-table")
                              if not data_df.empty else "<p>No data location found.</p>")
                has_result = True

                # Combine both results into a single downloadable CSV
                combined_parts = []
                if not voice_df.empty:
                    vdf = voice_df.copy()
                    vdf.insert(0, "LOCATION_TYPE", "VOICE")
                    combined_parts.append(vdf)
                if not data_df.empty:
                    ddf = data_df.copy()
                    ddf.insert(0, "LOCATION_TYPE", "DATA")
                    combined_parts.append(ddf)

                if combined_parts:
                    latest_df = pd.concat(combined_parts, ignore_index=True, sort=False)
                    latest_filename = f"LAST_CALL_LOCATION_{msisdn}.csv"
                else:
                    latest_df = None
                    latest_filename = None
            except Exception as e:
                voice_table = f"<p style='color:red'>Error: {e}</p>"

    return render_template("CDR14_last_call_location.html",
                           voice_table=voice_table, data_table=data_table,
                           has_result=has_result)


# ==================== DOWNLOAD CSV ====================
@app.route("/download_csv")
def download_csv():
    if latest_df is None:
        return "No data available", 400

    buf = io.StringIO()
    latest_df.to_csv(buf, index=False)
    buf.seek(0)

    return send_file(
        io.BytesIO(buf.getvalue().encode()),
        mimetype="text/csv",
        as_attachment=True,
        download_name=latest_filename or "cdr_data.csv",
    )


# ==================== RUN ====================
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=10001, debug=True)