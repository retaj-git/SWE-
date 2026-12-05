from flask import Blueprint, render_template, request, redirect, url_for, session, flash
from extensions import db
from controllers.auth_routimport os
import uuid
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
from werkzeug.utils import secure_filename

from controllers.auth_routes import verify_role_access
from models.finance import ClubBudget, ExpenseRequest
from models.user_club import StudentClub

finance_bp = Blueprint("finance", __name__)

ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png", "pdf"}


def _leader_club():
    return (
        StudentClub.query.filter_by(
            leaderID=session.get("user_id"), approvalStatus="Approved"
        )
        .order_by(StudentClub.clubID.asc())
        .first()
    )


def _latest_budget(club_id):
    return (
        ClubBudget.query.filter_by(clubID=club_id)
        .order_by(ClubBudget.budgetID.desc())
        .first()
    )


def _approved_total(expenses):
    total = Decimal("0.00")
    for expense in expenses:
        if expense.auditStatus == "Approved":
            total += Decimal(str(expense.amount))
    return total


@finance_bp.route("/club/budget", methods=["GET"])
@verify_role_access("ClubLeader")
def club_budget():
    club = _leader_club()
    if not club:
        flash("No approved club is linked to your account yet.", "warning")
        return redirect(url_for("clubs.club_portal"))

    budget = _latest_budget(club.clubID)
    expenses = []
    if budget:
        expenses = (
            ExpenseRequest.query.filter_by(budgetID=budget.budgetID)
            .order_by(ExpenseRequest.expenseID.desc())
            .all()
        )

    return render_template(
        "finance/club_budget.html",
        club=club,
        budget=budget,
        expenses=expenses,
        approved_total=_approved_total(expenses),
    )


@finance_bp.route("/club/budget/expense", methods=["POST"])
@verify_role_access("ClubLeader")
def create_expense():
    club = _leader_club()
    if not club:
        flash("No approved club is linked to your account yet.", "warning")
        return redirect(url_for("clubs.club_portal"))

    budget = _latest_budget(club.clubID)
    if not budget:
        flash("No budget has been allocated to your club yet.", "warning")
        return redirect(url_for("finance.club_budget"))

    category = (request.form.get("category") or "").strip()
    amount_raw = (request.form.get("amount") or "").strip()
    receipt = request.files.get("receipt")

    if not category:
        flash("Please choose a category for the expense.", "danger")
        return redirect(url_for("finance.club_budget"))

    try:
        amount = Decimal(amount_raw)
        if amount <= Decimal("0.00"):
            raise InvalidOperation
    except (InvalidOperation, TypeError):
        flash("Please enter a valid amount.", "danger")
        return redirect(url_for("finance.club_budget"))

    if not receipt or not receipt.filename:
        flash("Please upload the receipt (JPG, PNG or PDF).", "danger")
        return redirect(url_for("finance.club_budget"))

    extension = (
        receipt.filename.rsplit(".", 1)[-1].lower() if "." in receipt.filename else ""
    )
    if extension not in ALLOWED_EXTENSIONS:
        flash("The receipt must be a JPG, PNG or PDF file.", "danger")
        return redirect(url_for("finance.club_budget"))

    if not budget.checkSufficientBalance(amount):
        flash("Insufficient funds: this expense is more than the remaining balance.", "danger")
        return redirect(url_for("finance.club_budget"))

    upload_folder = current_app.config["UPLOAD_FOLDER"]
    os.makedirs(upload_folder, exist_ok=True)
    filename = f"{uuid.uuid4().hex}_{secure_filename(receipt.filename)}"
    receipt.save(os.path.join(upload_folder, filename))

    ExpenseRequest(
        budgetID=budget.budgetID,
        amount=amount,
        category=category,
        receiptImagePath=f"uploads/receipts/{filename}",
        auditStatus="Pending Audit",
    ).save()es import verify_role_access

finance_bp = Blueprint("finance", __name__)
flash("Expense submitted and waiting for the admin audit.", "success")
    return redirect(url_for("finance.club_budget"))


@finance_bp.route("/admin/expenses", methods=["GET"])
@verify_role_access("SystemAdmin")
def audit_expenses():
    budgets = ClubBudget.query.order_by(ClubBudget.budgetID.desc()).all()
    expenses = ExpenseRequest.query.order_by(ExpenseRequest.expenseID.desc()).all()
    clubs = (
        StudentClub.query.filter_by(approvalStatus="Approved")
        .order_by(StudentClub.clubName.asc())
        .all()
    )

    return render_template(
        "finance/audit_expenses.html",
        budgets=budgets,
        expenses=expenses,
        clubs=clubs,
        club_names={club.clubID: club.clubName for club in clubs},
    )


@finance_bp.route("/admin/budget", methods=["POST"])
@verify_role_access("SystemAdmin")
def allocate_budget():
    club_id = request.form.get("club_id", type=int)
    semester = (request.form.get("academic_semester") or "").strip()
    amount_raw = (request.form.get("allocated_amount") or "").strip()

    try:
        amount = Decimal(amount_raw)
        if not club_id or not semester or amount <= Decimal("0.00"):
            raise InvalidOperation
    except (InvalidOperation, TypeError):
        flash("Please enter a valid club, semester and amount.", "danger")
        return redirect(url_for("finance.audit_expenses"))

    budget = ClubBudget.query.filter_by(
        clubID=club_id, academicSemester=semester
    ).first()

    if budget:
        difference = amount - Decimal(str(budget.allocatedAmount))
        new_remaining = Decimal(str(budget.remainingBalance)) + difference
        if new_remaining < Decimal("0.00"):
            flash("This amount is lower than what the club has already spent.", "danger")
            return redirect(url_for("finance.audit_expenses"))
        budget.allocatedAmount = amount
        budget.remainingBalance = new_remaining
        budget.save()
        flash("The club budget was updated.", "success")
    else:
        ClubBudget(
            clubID=club_id,
            academicSemester=semester,
            allocatedAmount=amount,
            remainingBalance=amount,
        ).save()
        flash("The club budget was allocated.", "success")

    return redirect(url_for("finance.audit_expenses"))


@finance_bp.route("/admin/expenses/<int:expense_id>/decision", methods=["POST"])
@verify_role_access("SystemAdmin")
def expense_decision(expense_id):
    decision = (request.form.get("decision") or "").lower()
    expense = ExpenseRequest.query.get_or_404(expense_id)
    budget = ClubBudget.query.get(expense.budgetID)

    if expense.auditStatus != "Pending Audit":
        flash("This expense has already been audited.", "info")
        return redirect(url_for("finance.audit_expenses"))

    if decision == "approve":
        if not budget:
            flash("The budget linked to this expense no longer exists.", "danger")
        elif not budget.checkSufficientBalance(expense.amount):
            flash("Insufficient remaining balance to approve this expense.", "danger")
        else:
            budget.deductBalance(expense.amount)
            expense.auditStatus = "Approved"
            expense.save()
            flash("Expense approved and deducted from the club budget.", "success")
    elif decision == "reject":
        expense.auditStatus = "Rejected"
        expense.save()
        flash("Expense rejected.", "warning")
    else:
        flash("Invalid action.", "danger")

    return redirect(url_for("finance.audit_expenses"))
# TODO (Salsabel - FR-13, FR-14, FR-15):
# - GET/POST /admin/finance (SystemAdmin) -> finance/audit_expenses.html
# - GET/POST /club/budget (ClubLeader) -> finance/club_budget.html
