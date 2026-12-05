from datetime import date
from decimal import Decimal
from extensions import db


class ClubBudget(db.Model):
    __tablename__ = "budgets"

    budgetID = db.Column(db.Integer, primary_key=True, autoincrement=True)
    clubID = db.Column(db.Integer, db.ForeignKey("clubs.clubID", ondelete="CASCADE"), nullable=False)
    academicSemester = db.Column(db.String(30), nullable=False)
    allocatedAmount = db.Column(db.Numeric(10, 2), nullable=False)
    remainingBalance = db.Column(db.Numeric(10, 2), nullable=False)

    club = db.relationship("StudentClub", backref=db.backref("budgets", lazy=True))
    expenses = db.relationship(
        "ExpenseRequest",
        backref="budget",
        lazy=True,
        cascade="all, delete-orphan",
    )

    @property
    def spent_amount(self) -> Decimal:
        return Decimal(str(self.allocatedAmount)) - Decimal(str(self.remainingBalance))

    @property
    def pending_amount(self) -> Decimal:
        total = sum(
            (Decimal(str(e.amount)) for e in self.expenses if e.auditStatus == "Pending Audit"),
            Decimal("0.00"),
        )
        return total

    @property
    def available_to_request(self) -> Decimal:
        """Remaining balance minus currently pending expense requests."""
        return Decimal(str(self.remainingBalance)) - self.pending_amount

    def canCoverExpense(self, amount: Decimal) -> bool:
        return Decimal("0.00") < amount <= self.available_to_request

    def deductExpense(self, amount: Decimal) -> bool:
        amount = Decimal(str(amount))
        if amount <= Decimal("0.00") or amount > Decimal(str(self.remainingBalance)):
            return False
        self.remainingBalance = Decimal(str(self.remainingBalance)) - amount
        return True

    def save(self) -> None:
        db.session.add(self)
        db.session.commit()

    def __repr__(self) -> str:
        return f"<ClubBudget {self.budgetID}: Club={self.clubID} ({self.academicSemester})>"


class ExpenseRequest(db.Model):
    __tablename__ = "expenses"

    expenseID = db.Column(db.Integer, primary_key=True, autoincrement=True)
    budgetID = db.Column(db.Integer, db.ForeignKey("budgets.budgetID", ondelete="CASCADE"), nullable=False)
    amount = db.Column(db.Numeric(10, 2), nullable=False)
    category = db.Column(db.String(50), nullable=False)
    receiptImagePath = db.Column(db.String(255), nullable=False)
    submissionDate = db.Column(db.Date, nullable=False, default=date.today)
    auditStatus = db.Column(db.String(20), nullable=False, default="Pending Audit")  # Pending Audit, Approved, Rejected

    def approve(self) -> bool:
        """Approve expense and deduct amount from the parent club budget (FR-15)."""
        if self.auditStatus != "Pending Audit" or not self.budget:
            return False
        if not self.budget.deductExpense(Decimal(str(self.amount))):
            return False
        self.auditStatus = "Approved"
        db.session.commit()
        return True

    def reject(self) -> bool:
        """Reject expense without deducting from budget (FR-15)."""
        if self.auditStatus != "Pending Audit":
            return False
        self.auditStatus = "Rejected"
        db.session.commit()
        return True

    def save(self) -> None:
        db.session.add(self)
        db.session.commit()

    def __repr__(self) -> str:
        return f"<ExpenseRequest {self.expenseID}: {self.amount} EGP ({self.auditStatus})>"