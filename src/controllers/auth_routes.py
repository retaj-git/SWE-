from functools import wraps
from flask import Blueprint, render_template, request, redirect, url_for, session, flash, abort
from models.user_club import User

auth_bp = Blueprint("auth", __name__)


def verify_role_access(*allowed_roles):
    """Decorator enforcing Role-Based Access Control (FR-01 & NFR-02)."""
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if "user_id" not in session:
                flash("Please log in to access this page.", "warning")
                return redirect(url_for("auth.login"))
            if allowed_roles and session.get("role") not in allowed_roles:
                abort(403)
            return f(*args, **kwargs)
        return decorated_function
    return decorator


@auth_bp.app_errorhandler(403)
def forbidden_error(error):
    return render_template("errors/403.html"), 403


@auth_bp.route("/")
def index():
    if "user_id" in session:
        role = session.get("role")
        if role == "SystemAdmin":
            return redirect(url_for("clubs.admin_clubs"))
        elif role == "ClubLeader":
            return redirect(url_for("clubs.club_portal"))
        return redirect(url_for("auth.profile"))
    return redirect(url_for("auth.login"))


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("university_email", "").strip().lower()
        password = request.form.get("password", "")
        contact_phone = request.form.get("contact_phone", "").strip()

        if not full_name or not email or not password:
            flash("All required fields must be filled.", "danger")
            return render_template("auth/register.html")

        if User.findByEmail(email):
            flash("This university email is already registered.", "warning")
            return render_template("auth/register.html")

        new_user = User(
            fullName=full_name,
            universityEmail=email,
            role="Student",
            contactPhone=contact_phone or None,
        )
        new_user.set_password(password)
        new_user.save()

        flash("Account created successfully! Please log in.", "success")
        return redirect(url_for("auth.login"))

    return render_template("auth/register.html")


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("university_email", "").strip().lower()
        password = request.form.get("password", "")

        user = User.findByEmail(email)
        if user and user.verifyPassword(password):
            session["user_id"] = user.userID
            session["full_name"] = user.fullName
            session["role"] = user.role
            flash(f"Welcome back, {user.fullName}!", "success")

            if user.role == "SystemAdmin":
                return redirect(url_for("clubs.admin_clubs"))
            elif user.role == "ClubLeader":
                return redirect(url_for("clubs.club_portal"))
            return redirect(url_for("auth.profile"))

        flash("Invalid university email or password.", "danger")

    return render_template("auth/login.html")


@auth_bp.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("auth.login"))


@auth_bp.route("/profile", methods=["GET", "POST"])
@verify_role_access("Student", "ClubLeader", "SystemAdmin")
def profile():
    user = User.query.get_or_404(session["user_id"])

    if request.method == "POST":
        full_name = request.form.get("full_name", user.fullName)
        contact_phone = request.form.get("contact_phone", "")
        if not full_name.strip():
            flash("Full name cannot be empty.", "danger")
        else:
            user.updateProfile(full_name, contact_phone)
            session["full_name"] = user.fullName
            flash("Profile updated successfully!", "success")
        return redirect(url_for("auth.profile"))

    return render_template("auth/profile.html", user=user)