import csv
import io
import os
import uuid
from datetime import date
from decimal import Decimal, InvalidOperation
from flask import (
    Blueprint,
    Response,
    abort,
    current_app,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    send_from_directory,
    session,
    url_for,
)
from models.user_club import StudentClub
from models.finance import ClubBudget, ExpenseRequest
from models.notification import Notification
from controllers.auth_routes import verify_role_access
from services.email_service import send_email

finance_bp = Blueprint("finance", __name__)

ALLOWED_RECEIPT_EXTENSIONS = {"png", "jpg", "jpeg", "webp", "pdf"}
EXPENSE_CATEGORIES = [
    "Event Catering",
    "Equipment & Hardware",
    "Marketing & Printing",
    "Venue & Decorations",
    "Transportation",
    "Guest Speaker Honorarium",
    "Other",
]


def _save_private_receipt(file_obj) -> str:
    """FR-14 & NFR-02: Save receipt outside static/ in PRIVATE_RECEIPT_FOLDER."""
    if not file_obj or not file_obj.filename:
        raise ValueError("Receipt file is required for every expense request.")
    if "." not in file_obj.filename:
        raise ValueError("Invalid receipt file format.")

    ext = file_obj.filename.rsplit(".", 1)[1].lower()
    if ext not in ALLOWED_RECEIPT_EXTENSIONS:
        raise ValueError("Receipt must be PNG, JPG, JPEG, WEBP, or PDF.")

    private_dir = current_app.config.get(
        "PRIVATE_RECEIPT_FOLDER",
        os.path.join(current_app.root_path, "instance", "private_receipts"),
    )
    os.makedirs(private_dir, exist_ok=True)

    filename = f"receipt_{uuid.uuid4().hex[:12]}.{ext}"
    file_obj.save(os.path.join(private_dir, filename))
    return filename


def _safe_csv_cell(value) -> str:
    """Prevent spreadsheet formula injection in exported CSV cells."""
    text = "" if value is None else str(value)
    if text and text[0] in ("=", "+", "-", "@"):
        return "'" + text
    return text


def _get_approved_leader_clubs(leader_id: int):
    return [
        c for c in StudentClub.getByLeader(leader_id)
        if c.approvalStatus == "Approved"
    ]


@finance_bp.route("/finance/budget")
@finance_bp.route("/club/budget")
@verify_role_access("ClubLeader")
def club_budget():
    """FR-13, FR-14 & FR-16: Club Leader Budget Overview, Expense Submission & Analytics."""
    leader_clubs = _get_approved_leader_clubs(session["user_id"])

    if not leader_clubs:
        flash("You need an approved student club to access budget management.", "warning")
        return redirect(url_for("clubs.club_portal"))

    club_ids = [c.clubID for c in leader_clubs]
    selected_semester = request.args.get("semester", "All").strip() or "All"
    semesters = ClubBudget.get_distinct_semesters(club_ids=club_ids)

    budgets = ClubBudget.get_for_clubs(club_ids, semester=selected_semester)
    all_leader_budgets = ClubBudget.get_for_clubs(club_ids)
    budget_ids = [b.budgetID for b in budgets]
    expenses = ExpenseRequest.get_for_budgets(budget_ids)

    financial_summary = ClubBudget.get_financial_summary(
        club_ids=club_ids,
        semester=selected_semester,
    )
    event_analytics = ClubBudget.get_event_engagement_analytics(club_ids=club_ids)

    return render_template(
        "finance/club_budget.html",
        clubs=leader_clubs,
        budgets=budgets,
        all_leader_budgets=all_leader_budgets,
        expenses=expenses,
        categories=EXPENSE_CATEGORIES,
        semesters=semesters,
        selected_semester=selected_semester,
        financial_summary=financial_summary,
        event_analytics=event_analytics,
    )


@finance_bp.route("/finance/expenses/submit", methods=["POST"])
@verify_role_access("ClubLeader")
def submit_expense():
    """FR-14 & NFR-02: Submit an expense request with mandatory private receipt upload."""
    budget_id = request.form.get("budget_id", type=int)
    category = request.form.get("category", "").strip()
    amount_str = request.form.get("amount", "").strip()

    budget = ClubBudget.findByID(budget_id)
    if not budget or not budget.club:
        flash("Invalid club budget selected.", "danger")
        return redirect(url_for("finance.club_budget"))

    if budget.club.leaderID != session["user_id"]:
        abort(403)

    if not category or not amount_str:
        flash("Please specify both expense category and amount.", "danger")
        return redirect(url_for("finance.club_budget"))

    try:
        amount = Decimal(amount_str).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        flash("Please enter a valid numeric amount.", "danger")
        return redirect(url_for("finance.club_budget"))

    if amount <= Decimal("0.00"):
        flash("Expense amount must be greater than zero.", "danger")
        return redirect(url_for("finance.club_budget"))

    if not budget.canCoverExpense(amount):
        flash(
            f"Insufficient available budget. Available to request: {budget.available_to_request:.2f} EGP.",
            "danger",
        )
        return redirect(url_for("finance.club_budget"))

    try:
        receipt_filename = _save_private_receipt(request.files.get("receipt_file"))
    except ValueError as err:
        flash(str(err), "danger")
        return redirect(url_for("finance.club_budget"))

    new_expense = ExpenseRequest(
        budgetID=budget.budgetID,
        amount=amount,
        category=category,
        receiptImagePath=receipt_filename,
        submissionDate=date.today(),
        auditStatus="Pending Audit",
    )
    new_expense.save()

    flash("Expense request submitted with receipt! Awaiting System Admin audit.", "success")
    return redirect(url_for("finance.club_budget"))


@finance_bp.route("/finance/receipts/<int:expense_id>")
@verify_role_access("ClubLeader", "SystemAdmin")
def view_receipt(expense_id):
    """NFR-02: RBAC & IDOR-protected private receipt inspection endpoint."""
    expense = ExpenseRequest.findByID(expense_id)
    if not expense or not expense.budget or not expense.budget.club:
        abort(404)

    if session.get("role") == "ClubLeader" and expense.budget.club.leaderID != session["user_id"]:
        abort(403)

    safe_filename = os.path.basename(expense.receiptImagePath or "")
    if not safe_filename:
        abort(404)

    private_dir = os.path.abspath(
        current_app.config.get(
            "PRIVATE_RECEIPT_FOLDER",
            os.path.join(current_app.root_path, "instance", "private_receipts"),
        )
    )
    if os.path.isfile(os.path.join(private_dir, safe_filename)):
        return send_from_directory(private_dir, safe_filename)

    # Legacy fallback for any pre-existing receipts saved under static/uploads/receipts
    legacy_dir = os.path.abspath(
        current_app.config.get(
            "UPLOAD_FOLDER",
            os.path.join(current_app.root_path, "static", "uploads", "receipts"),
        )
    )
    if os.path.isfile(os.path.join(legacy_dir, safe_filename)):
        return send_from_directory(legacy_dir, safe_filename)

    abort(404)


@finance_bp.route("/finance/audit")
@verify_role_access("SystemAdmin")
def audit_expenses():
    """FR-13, FR-15 & FR-16: System Admin Budget Allocation, Auditing & Analytics Dashboard."""
    status_filter = request.args.get("status", "Pending Audit").strip() or "Pending Audit"
    selected_semester = request.args.get("semester", "All").strip() or "All"
    selected_club_id = request.args.get("club_id", type=int)

    approved_clubs = StudentClub.getApprovedClubs()
    semesters = ClubBudget.get_distinct_semesters()

    club_filter_ids = [selected_club_id] if selected_club_id else None
    budgets = ClubBudget.get_all_ordered(club_id=selected_club_id, semester=selected_semester)
    expenses = ExpenseRequest.get_filtered(
        status=status_filter,
        club_ids=club_filter_ids,
        semester=selected_semester,
    )
    pending_count = ExpenseRequest.count_by_status("Pending Audit")

    financial_summary = ClubBudget.get_financial_summary(
        club_ids=club_filter_ids,
        semester=selected_semester,
    )
    event_analytics = ClubBudget.get_event_engagement_analytics(club_ids=club_filter_ids)

    return render_template(
        "finance/audit_expenses.html",
        approved_clubs=approved_clubs,
        budgets=budgets,
        expenses=expenses,
        status_filter=status_filter,
        semesters=semesters,
        selected_semester=selected_semester,
        selected_club_id=selected_club_id,
        pending_count=pending_count,
        financial_summary=financial_summary,
        event_analytics=event_analytics,
    )


@finance_bp.route("/finance/budgets/allocate", methods=["POST"])
@verify_role_access("SystemAdmin")
def allocate_budget():
    """FR-13: Allocate or top-up a semester budget for an approved student club."""
    club_id = request.form.get("club_id", type=int)
    semester = request.form.get("academic_semester", "").strip()
    amount_str = request.form.get("allocated_amount", "").strip()

    club = StudentClub.findByID(club_id) if club_id else None
    if not club or club.approvalStatus != "Approved":
        flash("Please select a valid approved club.", "danger")
        return redirect(url_for("finance.audit_expenses"))

    if not semester or not amount_str:
        flash("Academic semester and allocated amount are required.", "danger")
        return redirect(url_for("finance.audit_expenses"))

    try:
        amount = Decimal(amount_str).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        flash("Please enter a valid budget amount.", "danger")
        return redirect(url_for("finance.audit_expenses"))

    if amount <= Decimal("0.00"):
        flash("Allocated budget must be greater than zero.", "danger")
        return redirect(url_for("finance.audit_expenses"))

    budget, created = ClubBudget.allocate_or_topup(club.clubID, semester, amount)

    Notification.create_notification(
        user_id=club.leaderID,
        title=f"Budget {'Allocated' if created else 'Topped Up'}: {club.clubName}",
        message=(
            f"Student Affairs {'allocated' if created else 'added'} {amount:.2f} EGP "
            f"for {semester}. Current remaining balance: {Decimal(str(budget.remainingBalance)):.2f} EGP."
        ),
        notif_type="Finance",
    )

    if created:
        flash(f"Allocated {amount:.2f} EGP to {club.clubName} for {semester}.", "success")
    else:
        flash(f"Added {amount:.2f} EGP to {club.clubName}'s {semester} budget.", "success")

    return redirect(url_for("finance.audit_expenses"))


@finance_bp.route("/finance/expenses/<int:expense_id>/review", methods=["POST"])
@verify_role_access("SystemAdmin")
def review_expense(expense_id):
    """FR-15: Approve or Reject a submitted expense request with leader notifications."""
    expense = ExpenseRequest.findByID(expense_id)
    if not expense:
        abort(404)

    action = request.form.get("action", "").strip().lower()

    if expense.auditStatus != "Pending Audit":
        flash("This expense request has already been audited.", "warning")
        return redirect(url_for("finance.audit_expenses"))

    club = expense.budget.club if expense.budget else None

    if action == "approve":
        if expense.approve():
            if club:
                Notification.create_notification(
                    user_id=club.leaderID,
                    title=f"Expense Approved (#{expense.expenseID})",
                    message=(
                        f"Your {expense.category} expense of {Decimal(str(expense.amount)):.2f} EGP "
                        f"for '{club.clubName}' was approved. Remaining balance: "
                        f"{Decimal(str(expense.budget.remainingBalance)):.2f} EGP."
                    ),
                    notif_type="Finance",
                )
                if club.leader:
                    send_email(
                        club.leader.universityEmail,
                        f"Expense Approved: {club.clubName} (#{expense.expenseID})",
                        (
                            f"Hello {club.leader.fullName},\n\n"
                            f"Your expense request #{expense.expenseID} ({expense.category}) for "
                            f"{Decimal(str(expense.amount)):.2f} EGP has been approved.\n"
                            f"Remaining semester balance: {Decimal(str(expense.budget.remainingBalance)):.2f} EGP.\n\n"
                            f"Campus Event & Club Hub"
                        ),
                    )
            flash(
                f"Expense #{expense.expenseID} ({Decimal(str(expense.amount)):.2f} EGP) approved and deducted from club balance.",
                "success",
            )
        else:
            flash(
                "Cannot approve: Expense exceeds the club's current remaining balance.",
                "danger",
            )
    elif action == "reject":
        expense.reject()
        if club:
            Notification.create_notification(
                user_id=club.leaderID,
                title=f"Expense Rejected (#{expense.expenseID})",
                message=(
                    f"Your {expense.category} expense of {Decimal(str(expense.amount)):.2f} EGP "
                    f"for '{club.clubName}' was rejected by Student Affairs. No funds were deducted."
                ),
                notif_type="Finance",
            )
            if club.leader:
                send_email(
                    club.leader.universityEmail,
                    f"Expense Rejected: {club.clubName} (#{expense.expenseID})",
                    (
                        f"Hello {club.leader.fullName},\n\n"
                        f"Your expense request #{expense.expenseID} ({expense.category}) for "
                        f"{Decimal(str(expense.amount)):.2f} EGP was rejected during auditing.\n"
                        f"No funds were deducted from your remaining balance.\n\n"
                        f"Campus Event & Club Hub"
                    ),
                )
        flash(f"Expense #{expense.expenseID} has been rejected.", "info")
    else:
        flash("Invalid audit action.", "danger")

    return redirect(url_for("finance.audit_expenses"))


@finance_bp.route("/api/finance/analytics", methods=["GET"])
@verify_role_access("ClubLeader", "SystemAdmin")
def finance_analytics_api():
    """FR-16: Real-time JSON financial & event analytics endpoint for Chart.js."""
    role = session.get("role")
    semester = request.args.get("semester", "All").strip() or "All"
    requested_club_id = request.args.get("club_id", type=int)

    if role == "ClubLeader":
        leader_clubs = _get_approved_leader_clubs(session["user_id"])
        owned_ids = [c.clubID for c in leader_clubs]
        if requested_club_id is not None:
            if requested_club_id not in owned_ids:
                return jsonify({"error": "Unauthorized club scope."}), 403
            target_club_ids = [requested_club_id]
        else:
            target_club_ids = owned_ids
        scope = "club_leader"
    else:
        target_club_ids = [requested_club_id] if requested_club_id else None
        scope = "system_admin"

    financial_summary = ClubBudget.get_financial_summary(
        club_ids=target_club_ids,
        semester=semester,
    )
    category_spending = ExpenseRequest.get_category_breakdown(
        club_ids=target_club_ids,
        semester=semester,
        status="Approved",
    )
    status_breakdown = ExpenseRequest.get_status_breakdown(
        club_ids=target_club_ids,
        semester=semester,
    )
    event_analytics = ClubBudget.get_event_engagement_analytics(club_ids=target_club_ids)

    return jsonify(
        {
            "scope": scope,
            "semester": semester,
            "summary": {
                "total_allocated": financial_summary["total_allocated"],
                "total_spent": financial_summary["total_spent"],
                "total_pending": financial_summary["total_pending"],
                "total_remaining": financial_summary["total_remaining"],
                "utilization_pct": financial_summary["utilization_pct"],
            },
            "budgets": financial_summary["budgets"],
            "category_spending": category_spending,
            "status_breakdown": status_breakdown,
            "event_analytics": event_analytics,
        }
    ), 200


@finance_bp.route("/finance/reports/export", methods=["GET"])
@verify_role_access("ClubLeader", "SystemAdmin")
def export_financial_report():
    """FR-16: Export audited financial & expense ledger as downloadable CSV."""
    role = session.get("role")
    semester = request.args.get("semester", "All").strip() or "All"
    status = request.args.get("status", "All").strip() or "All"
    requested_club_id = request.args.get("club_id", type=int)

    if role == "ClubLeader":
        owned_ids = [c.clubID for c in _get_approved_leader_clubs(session["user_id"])]
        if requested_club_id is not None:
            if requested_club_id not in owned_ids:
                abort(403)
            target_club_ids = [requested_club_id]
        else:
            target_club_ids = owned_ids
    else:
        target_club_ids = [requested_club_id] if requested_club_id else None

    expenses = ExpenseRequest.get_filtered(
        status=status,
        club_ids=target_club_ids,
        semester=semester,
    )

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "Expense ID",
            "Submission Date",
            "Club Name",
            "Academic Semester",
            "Category",
            "Amount (EGP)",
            "Audit Status",
            "Budget Allocated (EGP)",
            "Budget Remaining (EGP)",
        ]
    )

    for exp in expenses:
        budget = exp.budget
        club_name = budget.club.clubName if (budget and budget.club) else ""
        writer.writerow(
            [
                exp.expenseID,
                exp.submissionDate.isoformat() if exp.submissionDate else "",
                _safe_csv_cell(club_name),
                _safe_csv_cell(budget.academicSemester if budget else ""),
                _safe_csv_cell(exp.category),
                f"{Decimal(str(exp.amount)):.2f}",
                _safe_csv_cell(exp.auditStatus),
                f"{Decimal(str(budget.allocatedAmount)):.2f}" if budget else "0.00",
                f"{Decimal(str(budget.remainingBalance)):.2f}" if budget else "0.00",
            ]
        )

    csv_content = output.getvalue()
    filename = f"financial_report_{date.today().isoformat()}.csv"
    return Response(
        csv_content,
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )