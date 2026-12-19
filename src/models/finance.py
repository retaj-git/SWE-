from datetime import date
from decimal import Decimal
from sqlalchemy import func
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
        return sum(
            (Decimal(str(e.amount)) for e in self.expenses if e.auditStatus == "Pending Audit"),
            Decimal("0.00"),
        )

    @property
    def available_to_request(self) -> Decimal:
        """Remaining balance minus currently pending expense requests."""
        return Decimal(str(self.remainingBalance)) - self.pending_amount

    @property
    def utilization_pct(self) -> float:
        allocated = Decimal(str(self.allocatedAmount))
        if allocated <= Decimal("0.00"):
            return 0.0
        return round(float((self.spent_amount / allocated) * Decimal("100")), 1)

    def canCoverExpense(self, amount: Decimal) -> bool:
        return Decimal("0.00") < amount <= self.available_to_request

    def deductExpense(self, amount: Decimal) -> bool:
        amount = Decimal(str(amount))
        if amount <= Decimal("0.00") or amount > Decimal(str(self.remainingBalance)):
            return False
        self.remainingBalance = Decimal(str(self.remainingBalance)) - amount
        return True

    @classmethod
    def findByID(cls, budget_id: int):
        if not budget_id:
            return None
        return db.session.get(cls, budget_id)

    @classmethod
    def get_for_clubs(cls, club_ids: list, semester: str = None):
        if not club_ids:
            return []
        query = cls.query.filter(cls.clubID.in_(club_ids))
        if semester and semester != "All":
            query = query.filter(cls.academicSemester == semester)
        return query.order_by(cls.budgetID.desc()).all()

    @classmethod
    def get_all_ordered(cls, club_id: int = None, semester: str = None):
        query = cls.query
        if club_id:
            query = query.filter(cls.clubID == club_id)
        if semester and semester != "All":
            query = query.filter(cls.academicSemester == semester)
        return query.order_by(cls.budgetID.desc()).all()

    @classmethod
    def get_distinct_semesters(cls, club_ids: list = None):
        query = db.session.query(cls.academicSemester).distinct()
        if club_ids is not None:
            if not club_ids:
                return []
            query = query.filter(cls.clubID.in_(club_ids))
        rows = query.order_by(cls.academicSemester.desc()).all()
        return [r[0] for r in rows]

    @classmethod
    def allocate_or_topup(cls, club_id: int, semester: str, amount: Decimal):
        """FR-13: Allocate a new semester budget or top up an existing one."""
        clean_semester = semester.strip()
        existing = cls.query.filter_by(
            clubID=club_id,
            academicSemester=clean_semester,
        ).first()

        if existing:
            existing.allocatedAmount = Decimal(str(existing.allocatedAmount)) + amount
            existing.remainingBalance = Decimal(str(existing.remainingBalance)) + amount
            db.session.commit()
            return existing, False

        new_budget = cls(
            clubID=club_id,
            academicSemester=clean_semester,
            allocatedAmount=amount,
            remainingBalance=amount,
        )
        db.session.add(new_budget)
        db.session.commit()
        return new_budget, True

    @classmethod
    def get_financial_summary(cls, club_ids: list = None, semester: str = None) -> dict:
        """FR-16: Aggregate budget allocation, approved spend, pending audit, and remaining balance."""
        if club_ids is not None:
            budgets = cls.get_for_clubs(club_ids, semester=semester)
        else:
            budgets = cls.get_all_ordered(semester=semester)

        total_allocated = sum((Decimal(str(b.allocatedAmount)) for b in budgets), Decimal("0.00"))
        total_remaining = sum((Decimal(str(b.remainingBalance)) for b in budgets), Decimal("0.00"))
        total_spent = total_allocated - total_remaining
        total_pending = sum((b.pending_amount for b in budgets), Decimal("0.00"))
        utilization_pct = (
            round(float((total_spent / total_allocated) * Decimal("100")), 1)
            if total_allocated > Decimal("0.00")
            else 0.0
        )

        budget_items = [
            {
                "budget_id": b.budgetID,
                "club_id": b.clubID,
                "club_name": b.club.clubName if b.club else f"Club #{b.clubID}",
                "semester": b.academicSemester,
                "allocated": float(Decimal(str(b.allocatedAmount))),
                "spent": float(b.spent_amount),
                "pending": float(b.pending_amount),
                "remaining": float(Decimal(str(b.remainingBalance))),
                "utilization_pct": b.utilization_pct,
            }
            for b in budgets
        ]

        return {
            "total_allocated": float(total_allocated),
            "total_spent": float(total_spent),
            "total_pending": float(total_pending),
            "total_remaining": float(total_remaining),
            "utilization_pct": utilization_pct,
            "budgets": budget_items,
        }

    @classmethod
    def get_event_engagement_analytics(cls, club_ids: list = None) -> dict:
        """FR-16: Compute event turnout, attendance rate, and average ratings (FR-20 integration)."""
        from models.event import Event
        from models.registration_ticket import EventRegistration
        from models.feedback import EventFeedback

        if club_ids is not None and not club_ids:
            return {
                "total_events": 0,
                "total_registrations": 0,
                "total_present": 0,
                "attendance_rate_pct": 0.0,
                "average_rating": 0.0,
                "total_reviews": 0,
                "events": [],
            }

        event_query = Event.query.filter(Event.status != "Cancelled")
        if club_ids is not None:
            event_query = event_query.filter(Event.clubID.in_(club_ids))
        events = event_query.order_by(Event.eventDate.desc()).all()

        if not events:
            return {
                "total_events": 0,
                "total_registrations": 0,
                "total_present": 0,
                "attendance_rate_pct": 0.0,
                "average_rating": 0.0,
                "total_reviews": 0,
                "events": [],
            }

        event_ids = [ev.eventID for ev in events]

        reg_rows = (
            db.session.query(
                EventRegistration.eventID,
                EventRegistration.attendanceStatus,
                func.count(EventRegistration.registrationID),
            )
            .filter(
                EventRegistration.eventID.in_(event_ids),
                EventRegistration.attendanceStatus.in_(["Registered", "Present"]),
            )
            .group_by(EventRegistration.eventID, EventRegistration.attendanceStatus)
            .all()
        )

        counts_by_event = {eid: {"registered": 0, "present": 0} for eid in event_ids}
        for eid, status, cnt in reg_rows:
            counts_by_event[eid]["registered"] += int(cnt)
            if status == "Present":
                counts_by_event[eid]["present"] += int(cnt)

        feedback_summaries = EventFeedback.get_summaries_for_events(event_ids)

        total_registrations = 0
        total_present = 0
        weighted_rating_sum = 0.0
        total_reviews = 0
        event_rows = []

        for ev in events:
            reg_count = counts_by_event[ev.eventID]["registered"]
            pres_count = counts_by_event[ev.eventID]["present"]
            rate = round((pres_count / reg_count) * 100, 1) if reg_count > 0 else 0.0

            fb = feedback_summaries.get(ev.eventID, {"average_rating": 0.0, "total_reviews": 0})
            total_registrations += reg_count
            total_present += pres_count
            weighted_rating_sum += fb["average_rating"] * fb["total_reviews"]
            total_reviews += fb["total_reviews"]

            event_rows.append(
                {
                    "event_id": ev.eventID,
                    "title": ev.title,
                    "club_name": ev.club.clubName if ev.club else "",
                    "event_date": ev.eventDate.isoformat(),
                    "status": ev.status,
                    "registered": reg_count,
                    "present": pres_count,
                    "attendance_rate_pct": rate,
                    "average_rating": fb["average_rating"],
                    "total_reviews": fb["total_reviews"],
                }
            )

        overall_attendance = (
            round((total_present / total_registrations) * 100, 1)
            if total_registrations > 0
            else 0.0
        )
        overall_rating = (
            round(weighted_rating_sum / total_reviews, 2)
            if total_reviews > 0
            else 0.0
        )

        return {
            "total_events": len(events),
            "total_registrations": total_registrations,
            "total_present": total_present,
            "attendance_rate_pct": overall_attendance,
            "average_rating": overall_rating,
            "total_reviews": total_reviews,
            "events": event_rows[:10],
        }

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

    @classmethod
    def findByID(cls, expense_id: int):
        if not expense_id:
            return None
        return db.session.get(cls, expense_id)

    @classmethod
    def get_for_budgets(cls, budget_ids: list, status: str = None):
        if not budget_ids:
            return []
        query = cls.query.filter(cls.budgetID.in_(budget_ids))
        if status and status != "All":
            query = query.filter(cls.auditStatus == status)
        return query.order_by(cls.submissionDate.desc(), cls.expenseID.desc()).all()

    @classmethod
    def get_filtered(cls, status: str = None, club_ids: list = None, semester: str = None):
        if club_ids is not None and not club_ids:
            return []
        query = cls.query.join(ClubBudget, cls.budgetID == ClubBudget.budgetID)
        if club_ids is not None:
            query = query.filter(ClubBudget.clubID.in_(club_ids))
        if semester and semester != "All":
            query = query.filter(ClubBudget.academicSemester == semester)
        if status and status != "All":
            query = query.filter(cls.auditStatus == status)
        return query.order_by(cls.submissionDate.desc(), cls.expenseID.desc()).all()

    @classmethod
    def count_by_status(cls, status: str, club_ids: list = None) -> int:
        if club_ids is not None and not club_ids:
            return 0
        query = cls.query.join(ClubBudget, cls.budgetID == ClubBudget.budgetID).filter(
            cls.auditStatus == status
        )
        if club_ids is not None:
            query = query.filter(ClubBudget.clubID.in_(club_ids))
        return query.count()

    @classmethod
    def get_category_breakdown(
        cls,
        club_ids: list = None,
        semester: str = None,
        status: str = "Approved",
    ) -> list:
        """FR-16: Real-time category spending breakdown for Chart.js visualizations."""
        if club_ids is not None and not club_ids:
            return []

        query = (
            db.session.query(
                cls.category,
                func.sum(cls.amount),
                func.count(cls.expenseID),
            )
            .join(ClubBudget, cls.budgetID == ClubBudget.budgetID)
        )
        if status and status != "All":
            query = query.filter(cls.auditStatus == status)
        if club_ids is not None:
            query = query.filter(ClubBudget.clubID.in_(club_ids))
        if semester and semester != "All":
            query = query.filter(ClubBudget.academicSemester == semester)

        rows = (
            query.group_by(cls.category)
            .order_by(func.sum(cls.amount).desc())
            .all()
        )
        return [
            {
                "category": cat,
                "total": round(float(total or 0), 2),
                "count": int(cnt or 0),
            }
            for cat, total, cnt in rows
        ]

    @classmethod
    def get_status_breakdown(cls, club_ids: list = None, semester: str = None) -> dict:
        """FR-16: Count and total value of expenses per audit status."""
        base = {
            "Approved": {"count": 0, "total": 0.0},
            "Pending Audit": {"count": 0, "total": 0.0},
            "Rejected": {"count": 0, "total": 0.0},
        }
        if club_ids is not None and not club_ids:
            return base

        query = (
            db.session.query(
                cls.auditStatus,
                func.count(cls.expenseID),
                func.sum(cls.amount),
            )
            .join(ClubBudget, cls.budgetID == ClubBudget.budgetID)
        )
        if club_ids is not None:
            query = query.filter(ClubBudget.clubID.in_(club_ids))
        if semester and semester != "All":
            query = query.filter(ClubBudget.academicSemester == semester)

        for status, cnt, total in query.group_by(cls.auditStatus).all():
            base[status] = {
                "count": int(cnt or 0),
                "total": round(float(total or 0), 2),
            }
        return base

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