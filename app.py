import os
from datetime import timedelta

from flask import (
    Flask, render_template, request, redirect, url_for, flash, session
)
from werkzeug.security import generate_password_hash, check_password_hash
from itsdangerous import URLSafeTimedSerializer, SignatureExpired, BadSignature
from flask_mail import Mail, Message
from pymongo import MongoClient
from dotenv import load_dotenv

load_dotenv()  # load from .env

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "devsecret")

# ---------- MongoDB ----------
MONGO_URI = os.getenv("MONGO_URI")
client = MongoClient(MONGO_URI)
db = client.get_default_database()  # uses the DB from the URI (contactApp)
users_col = db["users"]
contacts_col = db["contacts"]

# ---------- Mail ----------
app.config.update(
    MAIL_SERVER=os.getenv("MAIL_SERVER", "smtp.gmail.com"),
    MAIL_PORT=int(os.getenv("MAIL_PORT", 587)),
    MAIL_USE_TLS=os.getenv("MAIL_USE_TLS", "True") in ["True", "true", "1"],
    MAIL_USERNAME=os.getenv("MAIL_USERNAME"),
    MAIL_PASSWORD=os.getenv("MAIL_PASSWORD"),
    MAIL_DEFAULT_SENDER=os.getenv("MAIL_DEFAULT_SENDER", os.getenv("MAIL_USERNAME")),
)
mail = Mail(app)

# ---------- Token Serializer for reset links ----------
serializer = URLSafeTimedSerializer(app.secret_key)

# ---------- Helpers ----------
def logged_in_user():
    return session.get("user_email")

# ---------- Routes ----------
@app.route("/")
def index():
    user = logged_in_user()
    return render_template("index.html", user=user)


# ------- Register -------
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        email = request.form["email"].strip().lower()
        password = request.form["password"]

        if users_col.find_one({"email": email}):
            flash("Email already registered. Please login.", "warning")
            return redirect(url_for("login"))

        hashed = generate_password_hash(password)
        users_col.insert_one({"email": email, "password": hashed})
        flash("Registration successful — please login.", "success")
        return redirect(url_for("login"))

    return render_template("register.html")


# ------- Login -------
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"].strip().lower()
        password = request.form["password"]

        user = users_col.find_one({"email": email})
        if not user or not check_password_hash(user["password"], password):
            flash("Wrong email or password", "danger")
            return redirect(url_for("login"))

        session["user_email"] = email
        # Optional: set session permanent and timeout
        session.permanent = True
        app.permanent_session_lifetime = timedelta(hours=8)
        flash("Logged in successfully", "success")
        return redirect(url_for("index"))

    return render_template("login.html")


# ------- Logout -------
@app.route("/logout")
def logout():
    session.pop("user_email", None)
    flash("You have been logged out.", "info")
    return redirect(url_for("index"))


# ------- Forgot password (send email with token) -------
@app.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    if request.method == "POST":
        email = request.form["email"].strip().lower()
        user = users_col.find_one({"email": email})
        if not user:
            flash("If that email exists, a reset link will be sent.", "info")
            return redirect(url_for("login"))

        token = serializer.dumps(email, salt="password-reset-salt")
        reset_url = url_for("reset_password", token=token, _external=True)
        msg = Message(
            subject="Password reset for your account",
            recipients=[email],
        )
        msg.body = f"Hello.\n\nTo reset your password visit the link below (valid for 1 hour):\n\n{reset_url}\n\nIf you didn't request this, ignore this email."
        try:
            mail.send(msg)
            flash("A password reset link has been sent to your email.", "info")
        except Exception as e:
            # For debugging: print(e)
            flash("Failed to send email. Check mail server settings.", "danger")
        return redirect(url_for("login"))

    return render_template("forgot_password.html")


# ------- Reset password (token link) -------
@app.route("/reset-password/<token>", methods=["GET", "POST"])
def reset_password(token):
    try:
        email = serializer.loads(token, salt="password-reset-salt", max_age=3600)
    except SignatureExpired:
        flash("The reset link has expired. Please request a new one.", "warning")
        return redirect(url_for("forgot_password"))
    except BadSignature:
        flash("Invalid reset token.", "danger")
        return redirect(url_for("forgot_password"))

    if request.method == "POST":
        new_password = request.form["password"]
        hashed = generate_password_hash(new_password)
        users_col.update_one({"email": email}, {"$set": {"password": hashed}})
        flash("Password reset successful. Please login.", "success")
        return redirect(url_for("login"))

    return render_template("reset_password.html", email=email)


# ------- Contacts form (create new contact) -------
@app.route("/contacts", methods=["GET", "POST"])
def contacts():
    user = logged_in_user()
    if not user:
        flash("Please login to add contacts.", "warning")
        return redirect(url_for("login"))

    if request.method == "POST":
        mobile = request.form["mobile"].strip()
        email = request.form["email"].strip().lower()
        address = request.form["address"].strip()
        reg_no = request.form["reg_no"].strip()

        # Basic validation
        if not (mobile and email and address and reg_no):
            flash("Please fill all fields.", "warning")
            return redirect(url_for("contacts"))

        # Optionally enforce unique reg_no
        existing = contacts_col.find_one({"reg_no": reg_no})
        if existing:
            flash("A contact with that registration number already exists.", "warning")
            return redirect(url_for("contacts"))

        contacts_col.insert_one({
            "mobile": mobile,
            "email": email,
            "address": address,
            "reg_no": reg_no,
            "created_by": user
        })
        flash("Contact saved.", "success")
        return redirect(url_for("contacts"))

    # GET -> show all user's contacts (optional)
    user_contacts = list(contacts_col.find({"created_by": user}))
    return render_template("contacts.html", contacts=user_contacts)


# ------- Search by registration number -------
@app.route("/search", methods=["GET", "POST"])
def search():
    user = logged_in_user()
    if not user:
        flash("Please login to search contacts.", "warning")
        return redirect(url_for("login"))

    results = []
    if request.method == "POST":
        reg_no = request.form["reg_no"].strip()
        if reg_no:
            # search globally or limit to created_by=user if you want privacy
            results = list(contacts_col.find({"reg_no": reg_no}))
            if not results:
                flash("No contacts found with that registration number.", "info")
    return render_template("search.html", results=results)


# ------- Run -------
if __name__ == "__main__":
    app.run(debug=True)
