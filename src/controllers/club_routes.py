from flask import Blueprint, render_template, request, redirect, url_for, session, flash
from extensions import db
from models.user_club import StudentClub
from controllers.auth_routes import verify_role_access

club_bp = Blueprint("clubs", __name__)


@club_bp.route("/clubs/apply", methods=["GET", "POST"])
@verify_role_access("Student", "ClubLeader")
def apply_club():
    if request.method == "POST":
        club_name = request.form.get("club_name", "").strip()
        category = request.form.get("category", "").strip()
        description = request.form.get("description", "").strip()

        if not club_name or not category or not description:
            flash("Please complete all fields to submit your club request.", "danger")
            return render_template("clubs/club_portal.html", mode="apply", clubs=[])

        if StudentClub.query.filter_by(clubName=club_name).first():
            flash("A club with this name already exists.", "warning")
            return render_template("clubs/club_portal.html", mode="apply", clubs=[])

        club = StudentClub(
            leaderID=session["user_id"],
            clubName=club_name,
            category=category,
            description=description,
            approvalStatus="Pending",
        )
        club.save()
        flash("Club establishment request submitted! Awaiting Student Affairs approval.", "success")
        return redirect(url_for("auth.profile"))

    return render_template("clubs/club_portal.html", mode="apply", clubs=[])


@club_bp.route("/club/portal", methods=["GET", "POST"])
@verify_role_access("ClubLeader")
def club_portal():
    my_clubs = StudentClub.query.filter_by(leaderID=session["user_id"]).all()

    if request.method == "POST":
        club_id = request.form.get("club_id", type=int)
        club = StudentClub.query.get_or_404(club_id)
        if club.leaderID == session["user_id"]:
            club.updateClubDetails(
                request.form.get("description", club.description),
                request.form.get("category", club.category),
            )
            flash("Club details updated successfully!", "success")
        return redirect(url_for("clubs.club_portal"))

    return render_template("clubs/club_portal.html", mode="manage", clubs=my_clubs)


@club_bp.route("/admin/clubs")
@verify_role_access("SystemAdmin")
def admin_clubs():
    pending_clubs = StudentClub.query.filter_by(approvalStatus="Pending").all()
    all_clubs = StudentClub.query.order_by(StudentClub.creationDate.desc()).all()
    return render_template("clubs/admin_clubs.html", pending_clubs=pending_clubs, all_clubs=all_clubs)


@club_bp.route("/admin/clubs/<int:club_id>/decision", methods=["POST"])
@verify_role_access("SystemAdmin")
def club_decision(club_id):
    club = StudentClub.query.get_or_404(club_id)
    decision = request.form.get("decision")

    if decision == "Approved":
        club.approvalStatus = "Approved"
        if club.leader and club.leader.role == "Student":
            club.leader.role = "ClubLeader"
        db.session.commit()
        flash(f"Club '{club.clubName}' approved! {club.leader.fullName} is now a Club Leader.", "success")
    elif decision == "Rejected":
        club.updateApprovalStatus("Rejected")
        flash(f"Club '{club.clubName}' request was rejected.", "warning")

    return redirect(url_for("clubs.admin_clubs"))