from datetime import datetime, timezone
from extensions import db


def _utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class ClubMembership(db.Model):
    """FR-12: Student club membership applications and approval lifecycle."""
    __tablename__ = "club_memberships"
    __table_args__ = (
        db.UniqueConstraint("userID", "clubID", name="uq_user_club"),
    )

    membershipID = db.Column(db.Integer, primary_key=True, autoincrement=True)
    userID = db.Column(
        db.Integer, db.ForeignKey("users.userID", ondelete="CASCADE"), nullable=False
    )
    clubID = db.Column(
        db.Integer, db.ForeignKey("clubs.clubID", ondelete="CASCADE"), nullable=False
    )
    status = db.Column(db.String(20), nullable=False, default="Pending")
    appliedAt = db.Column(db.DateTime, nullable=False, default=_utc_now)
    reviewedAt = db.Column(db.DateTime, nullable=True)

    user = db.relationship(
        "User",
        backref=db.backref("memberships", lazy=True, cascade="all, delete-orphan"),
    )
    club = db.relationship(
        "StudentClub",
        backref=db.backref("membership_records", lazy=True, cascade="all, delete-orphan"),
    )

    @classmethod
    def findByID(cls, membership_id: int):
        return db.session.get(cls, membership_id)

    @classmethod
    def get_for_user_and_club(cls, user_id: int, club_id: int):
        return cls.query.filter_by(userID=user_id, clubID=club_id).first()

    @classmethod
    def is_approved_member(cls, user_id: int, club_id: int) -> bool:
        return (
            cls.query.filter_by(userID=user_id, clubID=club_id, status="Approved").first()
            is not None
        )

    @classmethod
    def apply(cls, user_id: int, club_id: int):
        """Create a Pending request or allow re-application after rejection."""
        existing = cls.get_for_user_and_club(user_id, club_id)
        if existing:
            if existing.status == "Approved":
                return existing, "already_approved"
            if existing.status == "Pending":
                return existing, "already_pending"
            existing.status = "Pending"
            existing.appliedAt = _utc_now()
            existing.reviewedAt = None
            db.session.commit()
            return existing, "reapplied"

        record = cls(
            userID=user_id,
            clubID=club_id,
            status="Pending",
            appliedAt=_utc_now(),
        )
        db.session.add(record)
        db.session.commit()
        return record, "created"

    def review(self, decision: str) -> None:
        if decision not in ("Approved", "Rejected"):
            raise ValueError("Decision must be 'Approved' or 'Rejected'.")
        self.status = decision
        self.reviewedAt = _utc_now()
        db.session.commit()

    @classmethod
    def get_for_user(cls, user_id: int, status: str = None):
        query = cls.query.filter_by(userID=user_id)
        if status:
            query = query.filter_by(status=status)
        return query.order_by(cls.appliedAt.desc()).all()

    @classmethod
    def get_for_clubs(cls, club_ids: list, status: str = None):
        if not club_ids:
            return []
        query = cls.query.filter(cls.clubID.in_(club_ids))
        if status:
            query = query.filter_by(status=status)
        return query.order_by(cls.appliedAt.desc()).all()

    def save(self) -> None:
        db.session.add(self)
        db.session.commit()


class ClubAnnouncement(db.Model):
    """FR-12: Exclusive member-only announcements published by Club Leaders."""
    __tablename__ = "club_announcements"

    announcementID = db.Column(db.Integer, primary_key=True, autoincrement=True)
    clubID = db.Column(
        db.Integer, db.ForeignKey("clubs.clubID", ondelete="CASCADE"), nullable=False
    )
    title = db.Column(db.String(150), nullable=False)
    content = db.Column(db.Text, nullable=False)
    createdAt = db.Column(db.DateTime, nullable=False, default=_utc_now)

    club = db.relationship(
        "StudentClub",
        backref=db.backref("announcements", lazy=True, cascade="all, delete-orphan"),
    )

    @classmethod
    def findByID(cls, announcement_id: int):
        return db.session.get(cls, announcement_id)

    @classmethod
    def create_announcement(cls, club_id: int, title: str, content: str):
        announcement = cls(
            clubID=club_id,
            title=title.strip(),
            content=content.strip(),
            createdAt=_utc_now(),
        )
        db.session.add(announcement)
        db.session.commit()
        return announcement

    @classmethod
    def get_for_club(cls, club_id: int):
        return cls.query.filter_by(clubID=club_id).order_by(cls.createdAt.desc()).all()

    @classmethod
    def get_for_clubs(cls, club_ids: list):
        if not club_ids:
            return []
        return (
            cls.query.filter(cls.clubID.in_(club_ids))
            .order_by(cls.createdAt.desc())
            .all()
        )

    def delete(self) -> None:
        db.session.delete(self)
        db.session.commit()