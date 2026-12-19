from flask import Blueprint, render_template, request, redirect, url_for, session, flash, abort, jsonify
from models.user_club import User, StudentClub
from models.membership import ClubMembership, ClubAnnouncement
from models.notification import Notification
from controllers.auth_routes import verify_role_access
from services.email_service import send_membership_decision_email

club_bp = Blueprint("clubs", __name__)

CLUB_CATEGORIES = ["All", "Tech", "Academic", "Cultural", "Sports"]


@club_bp.route("/clubs")
@verify_role_access("Student", "ClubLeader", "SystemAdmin")
def clubs_list():
    """FR-12: Browse approved clubs and check membership status."""
    category = request.args.get("category", "All").strip()
    search = request.args.get("q", "").strip()
    approved_clubs = StudentClub.getApprovedClubs(category=category, search=search)

    user_memberships = ClubMembership.get_for_user(session["user_id"])
    membership_map = {m.clubID: m.status for m in user_memberships}

    return render_template(
        "clubs/clubs_list.html",
        clubs=approved_clubs,
        membership_map=membership_map,
        categories=CLUB_CATEGORIES,
        selected_category=category,
        search_query=search,
    )


@club_bp.route("/clubs/<int:club_id>")
@verify_role_access("Student", "ClubLeader", "SystemAdmin")
def club_details(club_id):
    """FR-12: Club details, join request button, and member-only announcements."""
    club = StudentClub.findByID(club_id)
    if not club:
        abort(404)

    user_id = session["user_id"]
    role = session.get("role")
    is_leader = club.leaderID == user_id
    is_admin = role == "SystemAdmin"

    if club.approvalStatus != "Approved" and not (is_leader or is_admin):
        abort(403)

    membership = ClubMembership.get_for_user_and_club(user_id, club.clubID)
    is_approved_member = membership is not None and membership.status == "Approved"
    can_view_announcements = is_approved_member or is_leader or is_admin
    announcements = ClubAnnouncement.get_for_club(club.clubID) if can_view_announcements else []

    return render_template(
        "clubs/club_details.html",
        club=club,
        membership=membership,
        is_leader=is_leader,
        is_admin=is_admin,
        can_view_announcements=can_view_announcements,
        announcements=announcements,
    )


@club_bp.route("/clubs/<int:club_id>/join", methods=["POST"])
@verify_role_access("Student", "ClubLeader")
def join_club(club_id):
    """FR-12: Submit a student membership application (Pending)."""
    club = StudentClub.findByID(club_id)
    if not club:
        abort(404)

    if club.approvalStatus != "Approved":
        flash("You can only apply to join approved clubs.", "warning")
        return redirect(url_for("clubs.clubs_list"))

    user_id = session["user_id"]
    if club.leaderID == user_id:
        flash("You are the leader of this club.", "info")
        return redirect(url_for("clubs.club_details", club_id=club.clubID))

    _, outcome = ClubMembership.apply(user_id, club.clubID)
    if outcome == "created":
        flash(f"Membership request submitted to '{club.clubName}'! Awaiting Club Leader review.", "success")
    elif outcome == "reapplied":
        flash(f"Re-application submitted to '{club.clubName}'! Awaiting Club Leader review.", "success")
    elif outcome == "already_pending":
        flash("You already have a pending membership request for this club.", "info")
    else:
        flash("You are already an approved member of this club.", "info")

    return redirect(url_for("clubs.club_details", club_id=club.clubID))


@club_bp.route("/clubs/apply", methods=["GET", "POST"])
@verify_role_access("Student", "ClubLeader")
def apply_club():
    """FR-03: Submit a formal request to establish a new student club."""
    if request.method == "POST":
        club_name = request.form.get("club_name", "").strip()
        category = request.form.get("category", "").strip()
        description = request.form.get("description", "").strip()
        faculty_advisor = request.form.get("faculty_advisor", "").strip()

        if not club_name or not category or not description:
            flash("Please complete all required fields to submit your club request.", "danger")
            return render_template("clubs/club_portal.html", mode="apply", clubs=[], show_onboarding=False)

        if StudentClub.findByName(club_name):
            flash("A club with this name already exists.", "warning")
            return render_template("clubs/club_portal.html", mode="apply", clubs=[], show_onboarding=False)

        full_description = f"{description}\n\nFaculty Advisor: {faculty_advisor}" if faculty_advisor else description

        club = StudentClub(
            leaderID=session["user_id"],
            clubName=club_name,
            category=category,
            description=full_description,
            approvalStatus="Pending",
        )
        club.save()
        flash("Club establishment request submitted! Awaiting Student Affairs approval.", "success")
        return redirect(url_for("auth.profile"))

    return render_template("clubs/club_portal.html", mode="apply", clubs=[], show_onboarding=False)


@club_bp.route("/club/portal", methods=["GET", "POST"])
@verify_role_access("ClubLeader")
def club_portal():
    """FR-03 & FR-19: Club Leader management portal with first-login onboarding modal."""
    user = User.findByID(session["user_id"])
    my_clubs = StudentClub.getByLeader(session["user_id"])

    if request.method == "POST":
        club_id = request.form.get("club_id", type=int)
        club = StudentClub.findByID(club_id)
        if not club:
            abort(404)
        if club.leaderID != session["user_id"]:
            abort(403)
        club.updateClubDetails(
            request.form.get("description", club.description),
            request.form.get("category", club.category),
        )
        flash("Club details updated successfully!", "success")
        return redirect(url_for("clubs.club_portal"))

    return render_template(
        "clubs/club_portal.html",
        mode="manage",
        clubs=my_clubs,
        show_onboarding=bool(user and user.isFirstLogin),
    )


@club_bp.route("/club/onboarding/complete", methods=["POST"])
@verify_role_access("ClubLeader")
def complete_onboarding():
    """FR-19: Mark the Club Leader onboarding tutorial as completed."""
    user = User.findByID(session["user_id"])
    if not user:
        abort(404)
    user.markOnboardingComplete()
    return jsonify({"status": "ok", "isFirstLogin": False}), 200


@club_bp.route("/club/memberships")
@verify_role_access("ClubLeader")
def membership_requests():
    """FR-12: Review membership applications and manage member-only announcements."""
    my_clubs = StudentClub.getByLeader(session["user_id"])
    club_ids = [club.clubID for club in my_clubs]
    approved_owned_clubs = [club for club in my_clubs if club.approvalStatus == "Approved"]

    pending_requests = ClubMembership.get_for_clubs(club_ids, status="Pending")
    approved_members = ClubMembership.get_for_clubs(club_ids, status="Approved")
    rejected_requests = ClubMembership.get_for_clubs(club_ids, status="Rejected")
    announcements = ClubAnnouncement.get_for_clubs(club_ids)

    return render_template(
        "clubs/membership_requests.html",
        my_clubs=approved_owned_clubs,
        pending_requests=pending_requests,
        approved_members=approved_members,
        rejected_requests=rejected_requests,
        announcements=announcements,
    )


@club_bp.route("/club/memberships/<int:membership_id>/decision", methods=["POST"])
@verify_role_access("ClubLeader")
def membership_decision(membership_id):
    """FR-12: Accept or reject a pending club membership request."""
    membership = ClubMembership.findByID(membership_id)
    if not membership:
        abort(404)
    if membership.club.leaderID != session["user_id"]:
        abort(403)

    decision = request.form.get("decision", "").strip()
    if decision not in ("Approved", "Rejected"):
        flash("Invalid membership decision.", "danger")
        return redirect(url_for("clubs.membership_requests"))

    membership.review(decision)
    Notification.create_notification(
        user_id=membership.userID,
        title=f"Membership {decision}: {membership.club.clubName}",
        message=f"Your membership request to '{membership.club.clubName}' has been {decision.lower()}.",
        notif_type="Membership",
    )
    if membership.user:
        send_membership_decision_email(membership.user, membership.club, decision)

    if decision == "Approved":
        flash(f"{membership.user.fullName} has been accepted into '{membership.club.clubName}'.", "success")
    else:
        flash(f"{membership.user.fullName}'s request was rejected.", "warning")

    return redirect(url_for("clubs.membership_requests"))


@club_bp.route("/club/announcements", methods=["POST"])
@verify_role_access("ClubLeader")
def create_announcement():
    """FR-12: Publish a member-only announcement for an owned approved club."""
    club_id = request.form.get("club_id", type=int)
    title = request.form.get("title", "").strip()
    content = request.form.get("content", "").strip()

    club = StudentClub.findByID(club_id)
    if not club:
        abort(404)
    if club.leaderID != session["user_id"]:
        abort(403)
    if club.approvalStatus != "Approved":
        flash("Only approved clubs can publish member announcements.", "warning")
        return redirect(url_for("clubs.membership_requests"))

    if not title or not content or len(title) > 150:
        flash("Please provide a valid title (max 150 chars) and message content.", "danger")
        return redirect(url_for("clubs.membership_requests"))

    ClubAnnouncement.create_announcement(club.clubID, title, content)
    flash("Member-only announcement published!", "success")
    return redirect(url_for("clubs.membership_requests"))


@club_bp.route("/club/announcements/<int:announcement_id>/delete", methods=["POST"])
@verify_role_access("ClubLeader")
def delete_announcement(announcement_id):
    """FR-12: Delete an announcement belonging to the leader's club."""
    announcement = ClubAnnouncement.findByID(announcement_id)
    if not announcement:
        abort(404)
    if announcement.club.leaderID != session["user_id"]:
        abort(403)
    announcement.delete()
    flash("Announcement deleted.", "info")
    return redirect(url_for("clubs.membership_requests"))


@club_bp.route("/admin/clubs")
@verify_role_access("SystemAdmin")
def admin_clubs():
    """FR-03: Student Affairs queue for club creation requests."""
    pending_clubs = StudentClub.getByStatus("Pending")
    all_clubs = StudentClub.getAllOrdered()
    return render_template("clubs/admin_clubs.html", pending_clubs=pending_clubs, all_clubs=all_clubs)


@club_bp.route("/admin/clubs/<int:club_id>/decision", methods=["POST"])
@verify_role_access("SystemAdmin")
def club_decision(club_id):
    """FR-03 & FR-19: Approve or reject a club request and elevate leader on approval."""
    club = StudentClub.findByID(club_id)
    if not club:
        abort(404)

    decision = request.form.get("decision", "").strip()
    if decision == "Approved":
        club.updateApprovalStatus("Approved")
        if club.leader:
            club.leader.elevateToClubLeader()
        leader_name = club.leader.fullName if club.leader else "the applicant"
        flash(f"Club '{club.clubName}' approved! {leader_name} is now a Club Leader.", "success")
    elif decision == "Rejected":
        club.updateApprovalStatus("Rejected")
        flash(f"Club '{club.clubName}' request was rejected.", "warning")

    return redirect(url_for("clubs.admin_clubs"))