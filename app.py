import os, sqlite3
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for, session, send_from_directory, flash, send_file
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
import compute_indices, map_generator
import geopandas as gpd
from shapely.geometry import Point
import pandas as pd

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, "data", "uploads")
PROCESSED_FOLDER = os.path.join(BASE_DIR, "data", "processed")
MAP_OUTPUT = os.path.join(BASE_DIR, "static", "maps", "map_with_filters.html")
GEOJSON_PATH = os.path.join(BASE_DIR, "data", "india_states.geojson")

for d in [UPLOAD_FOLDER, PROCESSED_FOLDER, os.path.dirname(MAP_OUTPUT), os.path.join(BASE_DIR,"static")]:
    os.makedirs(d, exist_ok=True)

app = Flask(__name__, template_folder="templates", static_folder="static")
app.secret_key = "replace_this_with_a_secure_random_key"

# simple sqlite user store
DB_PATH = os.path.join(BASE_DIR, "users.db")
def init_db():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE,
            password_hash TEXT,
            role TEXT
        )
    """)
    conn.commit()
    cur.execute("SELECT COUNT(*) FROM users")
    if cur.fetchone()[0] == 0:
        users = [
            ("student1", generate_password_hash("studentpass"), "student"),
            ("researcher1", generate_password_hash("researcherpass"), "researcher"),
            ("officer1", generate_password_hash("officerpass"), "officer")
        ]
        cur.executemany("INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)", users)
        conn.commit()
    conn.close()

def get_user(username):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT username, password_hash, role FROM users WHERE username=?", (username,))
    row = cur.fetchone()
    conn.close()
    return row

init_db()

# load states geojson if present
states_gdf = None
if os.path.exists(GEOJSON_PATH):
    try:
        states_gdf = gpd.read_file(GEOJSON_PATH).to_crs("EPSG:4326")
    except Exception as e:
        print("Could not load geojson:", e)

def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in {"csv","json"}

def assign_state_for_df(df):
    global states_gdf
    if states_gdf is None:
        df["State"] = "Unknown"
        return df
    # ensure latitude, longitude columns exist
    if not ("Latitude" in df.columns and "Longitude" in df.columns):
        df["Latitude"] = pd.to_numeric(df.get("latitude", df.get("lat", None)), errors="coerce")
        df["Longitude"] = pd.to_numeric(df.get("longitude", df.get("lon", None)), errors="coerce")
    gdf_points = gpd.GeoDataFrame(df.copy(), geometry=gpd.points_from_xy(df["Longitude"], df["Latitude"]), crs="EPSG:4326")
    try:
        joined = gpd.sjoin(gdf_points, states_gdf, how="left", predicate="within")
        if "NAME_1" in joined.columns:
            joined["State"] = joined["NAME_1"]
        elif "st_nm" in joined.columns:
            joined["State"] = joined["st_nm"]
        elif "state_name" in joined.columns:
            joined["State"] = joined["state_name"]
        else:
            joined["State"] = "Unknown"
        joined = pd.DataFrame(joined.drop(columns="geometry"))
        return joined
    except Exception as e:
        print("Spatial join failed:", e)
        df["State"] = "Unknown"
        return df

@app.route("/")
def landing():
    return render_template("landing.html")

@app.route("/login", methods=["GET","POST"])
def login():
    if request.method=="POST":
        username = request.form.get("username","").strip()
        password = request.form.get("password","")
        role = request.form.get("role")
        user = get_user(username)
        if user and user[2]==role and check_password_hash(user[1], password):
            session["username"] = username
            session["role"] = role
            flash("Logged in", "success")
            return redirect("/dashboard")
        flash("Invalid credentials", "danger")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")


@app.route("/dashboard", methods=["GET","POST"])
def dashboard():
    if "role" not in session:
        return redirect(url_for("login", next="/dashboard"))
    role = session["role"]
    processed_latest = None
    files = [f for f in os.listdir(PROCESSED_FOLDER) if f.lower().endswith(".csv")]
    files.sort(reverse=True)
    if files:
        processed_latest = os.path.join(PROCESSED_FOLDER, files[0])
    df = None
    if processed_latest:
        df = pd.read_csv(processed_latest)
    else:
        try:
            df = pd.read_csv(os.path.join("data","cleaneddata.csv"))
        except:
            df = None
    states = sorted(df["State"].dropna().unique()) if df is not None and "State" in df.columns else []
    selected_state = request.form.get("state","")
    selected_district = request.form.get("district","")
    if df is not None:
        if selected_state:
            df = df[df["State"]==selected_state]
        if selected_district:
            df = df[df["District"]==selected_district]
    districts = sorted(df["District"].dropna().unique()) if df is not None and "District" in df.columns else []
    return render_template("dashboard.html", role=role, states=states, districts=districts, tables=(df.head(200).to_html(classes='table table-striped') if df is not None else "No data"))

@app.route("/download")
def download_list():
    if "role" not in session:
        return redirect(url_for("login", next="/download"))
    if session["role"] not in ("student","researcher","officer"):
        return "Forbidden", 403
    files = [f for f in os.listdir(PROCESSED_FOLDER) if f.lower().endswith(".csv")]
    files.sort(reverse=True)
    file_info = [{"name":f,"size_kb":round(os.path.getsize(os.path.join(PROCESSED_FOLDER,f))/1024,1)} for f in files]
    return render_template("download.html", files=file_info)

@app.route("/download_file/<filename>")
def download_file(filename):
    if "role" not in session:
        return redirect(url_for("login", next=url_for("download_file", filename=filename)))
    if session["role"] not in ("student","researcher","officer"):
        return "Forbidden", 403
    return send_from_directory(PROCESSED_FOLDER, filename, as_attachment=True)

@app.route("/upload", methods=["GET","POST"])
def upload():
    if "role" not in session:
        return redirect(url_for("login", next="/upload"))
    if session["role"]!="officer":
        return "Forbidden", 403
    if request.method=="POST":
        file = request.files.get("file")
        if not file:
            flash("No file", "danger"); return redirect(request.url)
        if not allowed_file(file.filename):
            flash("Invalid file type", "danger"); return redirect(request.url)
        filename = secure_filename(file.filename)
        ts = datetime.utcnow().strftime("%Y%m%d%H%M%S")
        saved = os.path.join(UPLOAD_FOLDER, f"{ts}__{filename}")
        file.save(saved)
        try:
            processed = compute_indices.process_and_compute(saved, out_dir=PROCESSED_FOLDER)
            df = pd.read_csv(processed)
            df2 = assign_state_for_df(df)
            df2.to_csv(processed, index=False)
            map_generator.generate_map(processed, MAP_OUTPUT)
            flash("Uploaded and processed", "success")
            return redirect(url_for("upload"))
        except Exception as e:
            flash(f"Error: {e}", "danger")
            return redirect(request.url)
    return render_template("upload.html")

@app.route("/map")
def map_view():
    if os.path.exists(MAP_OUTPUT):
        return send_file(MAP_OUTPUT)
    return "Map not generated yet", 404

if __name__ == "__main__":
    try:
        proc = None
        pfiles = [f for f in os.listdir(PROCESSED_FOLDER) if f.lower().endswith(".csv")]
        pfiles.sort(reverse=True)
        if pfiles:
            proc = os.path.join(PROCESSED_FOLDER, pfiles[0])
        else:
            default_csv = os.path.join("data","cleaneddata.csv")
            if os.path.exists(default_csv):
                proc = compute_indices.process_and_compute(default_csv, out_dir=PROCESSED_FOLDER)
        if proc:
            df = pd.read_csv(proc)
            df2 = assign_state_for_df(df)
            df2.to_csv(proc, index=False)
            map_generator.generate_map(proc, MAP_OUTPUT)
            print("Initial map generated.")
    except Exception as e:
        print("Init map failed:", e)
    app.run(host="0.0.0.0", port=5000, debug=True)
