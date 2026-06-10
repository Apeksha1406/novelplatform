from flask import Flask, render_template, request, redirect, session, send_file
import sqlite3
from werkzeug.security import generate_password_hash, check_password_hash
import os
import uuid
from PyPDF2 import PdfReader, PdfWriter
import qrcode
import io
import base64

app = Flask(__name__)
app.secret_key = "admin_secret"

# ---------------- FOLDERS ----------------
UPLOAD_IMG = "static/uploads/images"
UPLOAD_PDF = "static/uploads/pdfs"
os.makedirs(UPLOAD_IMG, exist_ok=True)
os.makedirs(UPLOAD_PDF, exist_ok=True)

# ---------------- DATABASE ----------------
DB = "database.db"

def get_db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn

# ---------------- CREATE TABLES ----------------
with get_db() as conn:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS admin (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE,
            password TEXT
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE,
            email TEXT,
            password TEXT,
            subscribed INTEGER DEFAULT 0
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS books (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT,
            description TEXT,
            image_file TEXT,
            pdf_file TEXT
        )
    """)

    admin = conn.execute("SELECT * FROM admin").fetchone()
    if not admin:
        conn.execute(
            "INSERT INTO admin (username, password) VALUES (?, ?)",
            ("admin", generate_password_hash("admin123"))
        )
    conn.commit()

# ---------------- HOME ----------------
@app.route("/")
def home():
    return render_template("home.html")

# ---------------- ADMIN LOGIN ----------------
@app.route("/admin", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]

        conn = get_db()
        admin = conn.execute(
            "SELECT * FROM admin WHERE username=?",
            (username,)
        ).fetchone()
        conn.close()

        if admin and check_password_hash(admin["password"], password):
            session["admin"] = admin["username"]
            return redirect("/dashboard")

        return render_template("login.html", error="Invalid Admin Credentials")

    return render_template("login.html")

# ---------------- ADMIN DASHBOARD ----------------
@app.route("/dashboard")
def dashboard():
    if "admin" not in session:
        return redirect("/admin")
    return render_template("admin_dashboard.html")

# ---------------- VIEW USERS ----------------
@app.route("/admin/users")
def view_users():
    if "admin" not in session:
        return redirect("/admin")

    conn = get_db()
    users = conn.execute(
        "SELECT id, username, email, subscribed FROM users"
    ).fetchall()
    conn.close()
    return render_template("view_users.html", users=users)

# ---------------- VIEW SUBSCRIBED USERS ----------------
@app.route("/admin/subscriptions")
def view_subscriptions():
    if "admin" not in session:
        return redirect("/admin")

    conn = get_db()
    users = conn.execute(
        "SELECT id, username, email FROM users WHERE subscribed = 1"
    ).fetchall()
    conn.close()
    return render_template("subscriptions.html", users=users)

# ---------------- ADMIN UPLOAD ----------------
@app.route("/admin/upload", methods=["GET", "POST"])
def admin_upload():
    if "admin" not in session:
        return redirect("/admin")

    if request.method == "POST":
        title = request.form["title"]
        desc = request.form["desc"]
        image = request.files["image"]
        pdf = request.files["pdf"]

        img_name = f"{uuid.uuid4()}_{image.filename}"
        pdf_name = f"{uuid.uuid4()}_{pdf.filename}"

        image.save(os.path.join(UPLOAD_IMG, img_name))
        pdf.save(os.path.join(UPLOAD_PDF, pdf_name))

        conn = get_db()
        conn.execute(
            "INSERT INTO books (title, description, image_file, pdf_file) VALUES (?, ?, ?, ?)",
            (title, desc, img_name, pdf_name)
        )
        conn.commit()
        conn.close()
        return redirect("/admin/books")

    return render_template("admin_upload.html")

# ---------------- ADMIN MANAGE BOOKS ----------------
@app.route("/admin/books")
def admin_books():
    if "admin" not in session:
        return redirect("/admin")

    conn = get_db()
    books = conn.execute("SELECT * FROM books ORDER BY id ASC").fetchall()
    conn.close()
    return render_template("admin_books.html", books=books)

# ---------------- EDIT BOOK ----------------
@app.route("/admin/edit/<int:book_id>", methods=["GET", "POST"])
def edit_book(book_id):
    if "admin" not in session:
        return redirect("/admin")

    conn = get_db()
    book = conn.execute("SELECT * FROM books WHERE id=?", (book_id,)).fetchone()

    if request.method == "POST":
        title = request.form["title"]
        description = request.form["description"]

        conn.execute(
            "UPDATE books SET title=?, description=? WHERE id=?",
            (title, description, book_id)
        )
        conn.commit()
        conn.close()
        return redirect("/admin/books")

    conn.close()
    return render_template("edit_book.html", book=book)

# ---------------- DELETE BOOK ----------------
@app.route("/admin/delete/<int:book_id>")
def delete_book(book_id):
    if "admin" not in session:
        return redirect("/admin")

    conn = get_db()
    book = conn.execute("SELECT * FROM books WHERE id=?", (book_id,)).fetchone()

    if book:
        img = os.path.join(UPLOAD_IMG, book["image_file"])
        pdf = os.path.join(UPLOAD_PDF, book["pdf_file"])
        if os.path.exists(img):
            os.remove(img)
        if os.path.exists(pdf):
            os.remove(pdf)

        conn.execute("DELETE FROM books WHERE id=?", (book_id,))
        conn.commit()

    conn.close()
    return redirect("/admin/books")

# ---------------- USER REGISTER ----------------
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        try:
            conn = get_db()
            conn.execute(
                "INSERT INTO users (username, email, password) VALUES (?, ?, ?)",
                (
                    request.form["username"],
                    request.form["email"],
                    generate_password_hash(request.form["password"])
                )
            )
            conn.commit()
            conn.close()
            return redirect("/login")
        except:
            return render_template("register.html", error="Username already exists")

    return render_template("register.html")

# ---------------- USER LOGIN ----------------
@app.route("/login", methods=["GET", "POST"])
def user_login():
    if request.method == "POST":
        conn = get_db()
        user = conn.execute(
            "SELECT * FROM users WHERE username=?",
            (request.form["username"],)
        ).fetchone()
        conn.close()

        if user and check_password_hash(user["password"], request.form["password"]):
            session["user_id"] = user["id"]
            session["user"] = user["username"]
            session["subscribed"] = bool(user["subscribed"])
            return redirect("/user")

        return render_template("user_login.html", error="Invalid credentials")

    return render_template("user_login.html")

# ---------------- USER PAGE ----------------
@app.route("/user")
def user_page():
    if "user_id" not in session:
        return redirect("/login")

    conn = get_db()
    books = conn.execute("SELECT * FROM books").fetchall()
    conn.close()
    return render_template("user.html", books=books)

# ---------------- READ BOOK ----------------
@app.route("/book/<int:book_id>")
def view_book(book_id):

    if "user_id" not in session:
        return redirect("/login")

    conn = get_db()
    book = conn.execute("SELECT * FROM books WHERE id=?", (book_id,)).fetchone()
    conn.close()

    if not book:
        return "Book not found"

    return render_template(
        "read_book.html",
        book=book,
        pdf_file=book["pdf_file"],
        subscribed=session.get("subscribed", False),
        book_id=book_id
    )

# ---------------- PREVIEW ----------------
@app.route("/preview/<int:book_id>")
def preview_book(book_id):
    if "user_id" not in session:
        return redirect("/login")

    conn = get_db()
    book = conn.execute("SELECT * FROM books WHERE id=?", (book_id,)).fetchone()
    conn.close()

    pdf_path = os.path.join(UPLOAD_PDF, book["pdf_file"])
    preview_path = os.path.join(
        UPLOAD_PDF, f"preview_{book_id}_{uuid.uuid4().hex}.pdf"
    )

    reader = PdfReader(pdf_path)
    writer = PdfWriter()

    for i in range(min(2, len(reader.pages))):
        writer.add_page(reader.pages[i])

    with open(preview_path, "wb") as f:
        writer.write(f)

    return send_file(preview_path, as_attachment=False)

# ---------------- SUBSCRIBE ----------------
@app.route("/subscribe")
def subscribe():
    if "user_id" not in session:
        return redirect("/login")

    qr = qrcode.make("http://localhost:5000/payment-success")
    buf = io.BytesIO()
    qr.save(buf)
    img_b64 = base64.b64encode(buf.getvalue()).decode()

    return render_template("subscribe.html", qr_code=img_b64)

# ---------------- PAYMENT SUCCESS ----------------
@app.route("/payment-success")
def payment_success():
    if "user_id" not in session:
        return redirect("/login")

    conn = get_db()
    conn.execute(
        "UPDATE users SET subscribed=1 WHERE id=?",
        (session["user_id"],)
    )
    conn.commit()
    conn.close()

    session["subscribed"] = True
    return redirect("/user")

# ---------------- LOGOUT ----------------
@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")

# ---------------- RUN ----------------
if __name__ == "__main__":
    app.run(debug=True)