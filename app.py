import os
import sqlite3
from datetime import datetime
from werkzeug.utils import secure_filename
from functools import wraps
from flask import (
    Flask, render_template, request, redirect,
    url_for, flash, g, session
)

app = Flask(__name__)
app.secret_key = "lost-and-found-secret-key"

# --------------- Configuration ---------------
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DATABASE = os.path.join(BASE_DIR, "database.db")
UPLOAD_FOLDER = os.path.join(BASE_DIR, "static", "uploads")
ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png"}

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

# --------------- Admin credentials ---------------
ADMIN_USERNAME = "raja"
ADMIN_PASSWORD = "sing123"

CAMPUS_LOCATIONS = [
    "Library",
    "CV Raman",
    "Bhagat Singh",
    "Greenze",
    "Capitol",
    "Super Mart",
    "ADMIN BLOCK",
    "MAIN GATE",
    "MAIN FOOD COURT",
    "BBA PARKING AREA",
]


# --------------- Database helpers ---------------
def get_db():
    """Open a new database connection if there is none for the current request."""
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(exception):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    """Create the items table if it does not already exist."""
    db = sqlite3.connect(DATABASE)
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS items (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            title       TEXT    NOT NULL,
            description TEXT    NOT NULL,
            type        TEXT    NOT NULL,
            location    TEXT    NOT NULL,
            image_path  TEXT,
            contact     TEXT    NOT NULL,
            created_at  TEXT    NOT NULL,
            status      TEXT    NOT NULL DEFAULT 'Active'
        )
        """
    )
    db.commit()
    db.close()


# --------------- Utility ---------------
def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def time_ago(dt_str):
    """Return a human-readable 'time ago' string."""
    dt = datetime.strptime(dt_str, "%Y-%m-%d %H:%M:%S")
    diff = datetime.now() - dt
    seconds = int(diff.total_seconds())
    if seconds < 60:
        return "Just now"
    minutes = seconds // 60
    if minutes < 60:
        return f"{minutes}m ago"
    hours = minutes // 60
    if hours < 24:
        return f"{hours}h ago"
    days = hours // 24
    if days < 30:
        return f"{days}d ago"
    return dt.strftime("%b %d, %Y")


# Make time_ago available inside Jinja templates
app.jinja_env.globals.update(time_ago=time_ago)


# --------------- Admin auth helper ---------------
def admin_required(f):
    """Decorator that redirects to admin login if not authenticated."""
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get("admin_logged_in"):
            flash("Please log in to access the admin panel.", "warning")
            return redirect(url_for("admin_login"))
        return f(*args, **kwargs)
    return decorated


# --------------- Routes ---------------

@app.route("/")
def index():
    """Homepage feed with search, filter, and stats."""
    db = get_db()

    search = request.args.get("search", "").strip()
    item_type = request.args.get("type", "").strip()
    location = request.args.get("location", "").strip()

    query = "SELECT * FROM items WHERE 1=1"
    params = []

    if search:
        query += " AND (title LIKE ? OR description LIKE ?)"
        like = f"%{search}%"
        params.extend([like, like])

    if item_type in ("Lost", "Found"):
        query += " AND type = ?"
        params.append(item_type)

    if location:
        query += " AND location = ?"
        params.append(location)

    query += " ORDER BY created_at DESC LIMIT 20"
    items = db.execute(query, params).fetchall()

    # Most-lost-locations stats
    stats = db.execute(
        """
        SELECT location, COUNT(*) as cnt
        FROM items
        WHERE type = 'Lost'
        GROUP BY location
        ORDER BY cnt DESC
        LIMIT 5
        """
    ).fetchall()

    return render_template(
        "index.html",
        items=items,
        locations=CAMPUS_LOCATIONS,
        stats=stats,
        search=search,
        selected_type=item_type,
        selected_location=location,
    )


@app.route("/post", methods=["GET", "POST"])
def post():
    """Create a new lost / found post."""
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        item_type = request.form.get("type", "").strip()
        location = request.form.get("location", "").strip()
        contact = request.form.get("contact", "").strip()

        # Validation
        if not all([title, description, item_type, location, contact]):
            flash("Please fill in all required fields.", "danger")
            return render_template("post.html", locations=CAMPUS_LOCATIONS)

        # Handle image upload
        image_path = None
        file = request.files.get("image")
        if file and file.filename and allowed_file(file.filename):
            filename = secure_filename(file.filename)
            # Prefix with timestamp to avoid collisions
            filename = f"{int(datetime.now().timestamp())}_{filename}"
            file.save(os.path.join(app.config["UPLOAD_FOLDER"], filename))
            image_path = f"uploads/{filename}"

        created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        db = get_db()
        db.execute(
            """
            INSERT INTO items (title, description, type, location, image_path, contact, created_at, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'Active')
            """,
            (title, description, item_type, location, image_path, contact, created_at),
        )
        db.commit()
        flash("Post created successfully!", "success")
        return redirect(url_for("index"))

    return render_template("post.html", locations=CAMPUS_LOCATIONS)


@app.route("/item/<int:item_id>")
def item_detail(item_id):
    """View full details of a single post."""
    db = get_db()
    item = db.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
    if item is None:
        flash("Item not found.", "danger")
        return redirect(url_for("index"))
    return render_template("item_detail.html", item=item)


@app.route("/resolve/<int:item_id>", methods=["POST"])
def resolve(item_id):
    """Mark an item as Resolved (POST only to prevent accidental clicks)."""
    db = get_db()
    db.execute("UPDATE items SET status = 'Resolved' WHERE id = ?", (item_id,))
    db.commit()
    flash("Item marked as returned!", "success")
    return redirect(url_for("item_detail", item_id=item_id))


# --------------- Admin Routes ---------------

@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    """Admin login page."""
    if session.get("admin_logged_in"):
        return redirect(url_for("admin_dashboard"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").strip()
        if username == ADMIN_USERNAME and password == ADMIN_PASSWORD:
            session["admin_logged_in"] = True
            flash("Logged in as admin.", "success")
            return redirect(url_for("admin_dashboard"))
        else:
            flash("Invalid credentials.", "danger")

    return render_template("admin_login.html")


@app.route("/admin/dashboard")
@admin_required
def admin_dashboard():
    """Admin dashboard – view all posts with moderation controls."""
    db = get_db()
    items = db.execute("SELECT * FROM items ORDER BY created_at DESC").fetchall()
    return render_template("admin_dashboard.html", items=items)


@app.route("/admin/delete/<int:item_id>", methods=["POST"])
@admin_required
def admin_delete(item_id):
    """Delete a post (admin only)."""
    db = get_db()
    # Remove associated image file if it exists
    item = db.execute("SELECT image_path FROM items WHERE id = ?", (item_id,)).fetchone()
    if item and item["image_path"]:
        img_path = os.path.join(BASE_DIR, "static", item["image_path"])
        if os.path.exists(img_path):
            os.remove(img_path)
    db.execute("DELETE FROM items WHERE id = ?", (item_id,))
    db.commit()
    flash("Post deleted.", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/resolve/<int:item_id>", methods=["POST"])
@admin_required
def admin_resolve(item_id):
    """Mark an item as Resolved (admin action)."""
    db = get_db()
    db.execute("UPDATE items SET status = 'Resolved' WHERE id = ?", (item_id,))
    db.commit()
    flash("Item marked as returned.", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/logout")
def admin_logout():
    """Log out admin."""
    session.pop("admin_logged_in", None)
    flash("Logged out.", "info")
    return redirect(url_for("index"))


# --------------- App entry point ---------------
if __name__ == "__main__":
    init_db()
    print("\n  ✦  Lost & Found app is running at  http://127.0.0.1:5000\n")
    app.run(debug=True)
