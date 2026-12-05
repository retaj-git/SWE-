from extensions import db
from datetime import date
from decimal import Decimal

from extensions import db


class ClubBudget(db.Model):
    __tablename__ = "budgets"

    budgetID = db.Column(db.Integer, primary_key=True, autoincrement=True)
    clubID = db.Column(db.Integer, db.ForeignKey("clubs.clubID"), nullable=False)
    academicSemester = db.Column(db.String(30), nullable=False)
    allocatedAmount = db.Column(db.Numeric(10, 2), nullable=False)
    remainingBalance = db.Column(db.Numeric(10, 2), nullable=False)

    expenses = db.relationship(
        "ExpenseRequest",
        backref="budget",
        lazy=True,
        cascade="all, delete-orphan",
    )

    def checkSufficientBalance(self, amount):
        value = Decimal(str(amount))
        if value <= Decimal("0.00"):
            return False
        return Decimal(str(self.remainingBalance)) >= value

    def deductBalance(self, amount):
        value = Decimal(str(amount))
        if not self.checkSufficientBalance(value):
            raise ValueError("Insufficient balance")
        self.remainingBalance = Decimal(str(self.remainingBalance)) - value
        db.session.commit()
        return self.remainingBalance

    def save(self):
        db.session.add(self)
        db.session.commit()
        return self


class ExpenseRequest(db.Model):
    __tablename__ = "expenses"

    expenseID = db.Column(db.Integer, primary_key=True, autoincrement=True)
    budgetID = db.Column(db.Integer, db.ForeignKey("budgets.budgetID"), nullable=False)
    amount = db.Column(db.Numeric(10, 2), nullable=False)
    category = db.Column(db.String(50), nullable=False)
    receiptImagePath = db.Column(db.String(255), nullable=False)
    submissionDate = db.Column(db.Date, nullable=False, default=date.today)
    auditStatus = db.Column(db.String(20), nullable=False, default="Pending Audit")

    def save(self):
        db.session.add(self)
        db.session.commit()
        return self
# TODO (Salsabel):
# class ClubBudget(db.Model) -> __tablename__ = "budgets" (FK: clubs.clubID)
# class ExpenseRequest(db.Model) -> __tablename__ = "expenses" (FK: budgets.budgetID)
# Methods: checkSufficientBalance(), deductBalance()
