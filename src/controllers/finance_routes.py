import os
import uuid
from datetime import date
from decimal import Decimal, InvalidOperation
from flask import (
    Blueprint,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from extensions import db
from models.user_club import StudentClub
from models.finance import ClubBudget, ExpenseRequest
from controllers.auth_routes import verify_role_access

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


def _save_receipt(file_obj) -> str:
    if not file_obj or not file_obj.filename:
        raise ValueError("Receipt file is required for every expense request.")
    if "." not in file_obj.filename:
        raise ValueError("Invalid receipt file format.")

    ext = file_obj.filename.rsplit(".", 1)[1].lower()
    if ext not in ALLOWED_RECEIPT_EXTENSIONS:
        raise ValueError("Receipt must be PNG, JPG, JPEG, WEBP, or PDF.")

    upload_dir = current_app.config.get(
        "UPLOAD_FOLDER",
        os.path.join(current_app.root_path, "static", "uploads", "receipts"),
    )
    os.makedirs(upload_dir, exist_ok=True)

    filename = f"receipt_{uuid.uuid4().hex[:12]}.{ext}"
    file_obj.save(os.path.join(upload_dir, filename))
    return f"uploads/receipts/{filename}"


@finance_bp.route("/finance/budget")
@finance_bp.route("/club/budget")
@verify_role_access("ClubLeader")
def club_budget():
    """FR-13 & FR-14: Club Leader Budget Overview & Expense Submission Portal."""
    leader_clubs = (
        StudentClub.query.filter_by(leaderID=session["user_id"], approvalStatus="Approved")
        .order_by(StudentClub.clubName.asc())
        .all()
    )

    if not leader_clubs:
        flash("You need an approved student club to access budget management.", "warning")
        return redirect(url_for("clubs.club_portal"))

    club_ids = [c.clubID for c in leader_clubs]
    budgets = (
        ClubBudget.query.filter(ClubBudget.clubID.in_(club_ids))
        .order_by(ClubBudget.budgetID.desc())
        .all()
    )

    budget_ids = [b.budgetID for b in budgets]
    expenses = []
    if budget_ids:
        expenses = (
            ExpenseRequest.query.filter(ExpenseRequest.budgetID.in_(budget_ids))
            .order_by(ExpenseRequest.submissionDate.desc(), ExpenseRequest.expenseID.desc())
            .all()
        )

    return render_template(
        "finance/club_budget.html",
        clubs=leader_clubs,
        budgets=budgets,
        expenses=expenses,
        categories=EXPENSE_CATEGORIES,
    )


@finance_bp.route("/finance/expenses/submit", methods=["POST"])
@verify_role_access("ClubLeader")
def submit_expense():
    """FR-14: Submit an expense request with mandatory receipt image upload."""
    budget_id = request.form.get("budget_id", type=int)
    category = request.form.get("category", "").strip()
    amount_str = request.form.get("amount", "").strip()

    budget = ClubBudget.query.get(budget_id) if budget_id else None
    if not budget or not budget.club or budget.club.leaderID != session["user_id"]:
        flash("Invalid or unauthorized club budget selected.", "danger")
        return redirect(url_for("finance.club_budget"))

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
        receipt_path = _save_receipt(request.files.get("receipt_file"))
    except ValueError as err:
        flash(str(err), "danger")
        return redirect(url_for("finance.club_budget"))

    new_expense = ExpenseRequest(
        budgetID=budget.budgetID,
        amount=amount,
        category=category,
        receiptImagePath=receipt_path,
        submissionDate=date.today(),
        auditStatus="Pending Audit",
    )
    new_expense.save()

    flash("Expense request submitted with receipt! Awaiting System Admin audit.", "success")
    return redirect(url_for("finance.club_budget"))


@finance_bp.route("/finance/audit")
@verify_role_access("SystemAdmin")
def audit_expenses():
    """FR-13 & FR-15: System Admin Budget Allocation & Expense Auditing Dashboard."""
    status_filter = request.args.get("status", "Pending Audit").strip()

    approved_clubs = (
        StudentClub.query.filter_by(approvalStatus="Approved")
        .order_by(StudentClub.clubName.asc())
        .all()
    )
    budgets = ClubBudget.query.order_by(ClubBudget.budgetID.desc()).all()

    expense_query = ExpenseRequest.query
    if status_filter and status_filter != "All":
        expense_query = expense_query.filter_by(auditStatus=status_filter)

    expenses = expense_query.order_by(
        ExpenseRequest.submissionDate.desc(),
        ExpenseRequest.expenseID.desc(),
    ).all()

    pending_count = ExpenseRequest.query.filter_by(auditStatus="Pending Audit").count()

    return render_template(
        "finance/audit_expenses.html",
        approved_clubs=approved_clubs,
        budgets=budgets,
        expenses=expenses,
        status_filter=status_filter,
        pending_count=pending_count,
    )


@finance_bp.route("/finance/budgets/allocate", methods=["POST"])
@verify_role_access("SystemAdmin")
def allocate_budget():
    """FR-13: Allocate or top-up a semester budget for an approved student club."""
    club_id = request.form.get("club_id", type=int)
    semester = request.form.get("academic_semester", "").strip()
    amount_str = request.form.get("allocated_amount", "").strip()

    club = StudentClub.query.get(club_id) if club_id else None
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

    existing_budget = ClubBudget.query.filter_by(
        clubID=club.clubID,
        academicSemester=semester,
    ).first()

    if existing_budget:
        existing_budget.allocatedAmount = Decimal(str(existing_budget.allocatedAmount)) + amount
        existing_budget.remainingBalance = Decimal(str(existing_budget.remainingBalance)) + amount
        db.session.commit()
        flash(
            f"Added {amount:.2f} EGP to {club.clubName}'s {semester} budget.",
            "success",
        )
    else:
        new_budget = ClubBudget(
            clubID=club.clubID,
            academicSemester=semester,
            allocatedAmount=amount,
            remainingBalance=amount,
        )
        new_budget.save()
        flash(
            f"Allocated {amount:.2f} EGP to {club.clubName} for {semester}.",
            "success",
        )

    return redirect(url_for("finance.audit_expenses"))


@finance_bp.route("/finance/expenses/<int:expense_id>/review", methods=["POST"])
@verify_role_access("SystemAdmin")
def review_expense(expense_id):
    """FR-15: Approve or Reject a submitted expense request."""
    expense = ExpenseRequest.query.get_or_404(expense_id)
    action = request.form.get("action", "").strip().lower()

    if expense.auditStatus != "Pending Audit":
        flash("This expense request has already been audited.", "warning")
        return redirect(url_for("finance.audit_expenses"))

    if action == "approve":
        if expense.approve():
            flash(
                f"Expense #{expense.expenseID} ({expense.amount:.2f} EGP) approved and deducted from club balance.",
                "success",
            )
        else:
            flash(
                "Cannot approve: Expense exceeds the club's current remaining balance.",
                "danger",
            )
    elif action == "reject":
        expense.reject()
        flash(f"Expense #{expense.expenseID} has been rejected.", "info")
    else:
        flash("Invalid audit action.", "danger")

    return redirect(url_for("finance.audit_expenses"))