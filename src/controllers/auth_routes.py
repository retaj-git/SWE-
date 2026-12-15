import os
import re
import uuid
from functools import wraps
from flask import (
    Blueprint, render_template, request, redirect,
    url_for, session, flash, abort, current_app
)
from models.user_club import User, StudentClub

auth_bp = Blueprint("auth", __name__)

PHONE_PATTERN = re.compile(r"^(01[0125]\d{8}|\+201[0125]\d{8}|\+\d{10,15})$")


def _allowed_image(filename: str) -> bool:
    if "." not in filename:
        return False
    ext = filename.rsplit(".", 1)[1].lower()
    return ext in current_app.config.get("ALLOWED_IMAGE_EXTENSIONS", {"png", "jpg", "jpeg", "webp"})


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


@auth_bp.app_errorhandler(413)
def file_too_large(error):
    flash("Uploaded file is too large. Maximum allowed size is 5MB.", "danger")
    return redirect(request.referrer or url_for("auth.profile"))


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

        if contact_phone and not PHONE_PATTERN.fullmatch(contact_phone):
            flash("Invalid phone format. Use a valid number like 01012345678 or +201012345678.", "danger")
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
        full_name = request.form.get("full_name", "").strip()
        contact_phone = request.form.get("contact_phone", "").strip()
        bio = request.form.get("bio", "").strip()
        selected_club_ids = request.form.getlist("affiliated_clubs", type=int)

        if not full_name:
            flash("Full name cannot be empty.", "danger")
            return redirect(url_for("auth.profile"))

        if contact_phone and not PHONE_PATTERN.fullmatch(contact_phone):
            flash("Invalid phone number format. Example: 01012345678 or +201012345678.", "danger")
            return redirect(url_for("auth.profile"))

        if len(bio) > 500:
            flash("Bio cannot exceed 500 characters.", "danger")
            return redirect(url_for("auth.profile"))

        new_picture_path = None
        picture_file = request.files.get("profile_picture")
        if picture_file and picture_file.filename:
            if not _allowed_image(picture_file.filename):
                flash("Invalid image format. Allowed formats: PNG, JPG, JPEG, WEBP.", "danger")
                return redirect(url_for("auth.profile"))

            upload_dir = current_app.config["PROFILE_UPLOAD_FOLDER"]
            os.makedirs(upload_dir, exist_ok=True)

            ext = picture_file.filename.rsplit(".", 1)[1].lower()
            filename = f"user_{user.userID}_{uuid.uuid4().hex[:8]}.{ext}"
            save_path = os.path.join(upload_dir, filename)
            picture_file.save(save_path)
            print("IMAGE SAVED AT:", os.path.abspath(save_path))

            # Remove old uploaded picture if it exists
            if user.profilePicture:
                old_full_path = os.path.join(current_app.root_path, "static", user.profilePicture)
                if os.path.exists(old_full_path):
                    try:
                        os.remove(old_full_path)
                    except OSError:
                        pass

            new_picture_path = f"uploads/profiles/{filename}"

        user.updateProfile(
            full_name=full_name,
            contact_phone=contact_phone,
            bio=bio,
            profile_picture=new_picture_path,
            club_ids=selected_club_ids,
        )
        session["full_name"] = user.fullName
        flash("Profile updated successfully!", "success")
        return redirect(url_for("auth.profile"))

    approved_clubs = StudentClub.query.filter_by(approvalStatus="Approved").order_by(StudentClub.clubName.asc()).all()
    affiliated_ids = {club.clubID for club in user.affiliated_clubs}

    return render_template(
        "auth/profile.html",
        user=user,
        approved_clubs=approved_clubs,
        affiliated_ids=affiliated_ids,
    )