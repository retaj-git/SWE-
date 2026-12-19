from datetime import datetime, timezone
from extensions import db


def _utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Notification(db.Model):
    """In-app notification record (FR-07, FR-08, FR-11, FR-17)."""
    __tablename__ = "notifications"

    notificationID = db.Column(db.Integer, primary_key=True, autoincrement=True)
    userID = db.Column(
        db.Integer, db.ForeignKey("users.userID", ondelete="CASCADE"), nullable=False, index=True
    )
    title = db.Column(db.String(150), nullable=False)
    message = db.Column(db.Text, nullable=False)
    notifType = db.Column(db.String(30), nullable=False, default="General")  # Ticket, Waitlist, Cancellation, Membership, General
    isRead = db.Column(db.Boolean, nullable=False, default=False)
    createdAt = db.Column(db.DateTime, nullable=False, default=_utc_now)

    user = db.relationship(
        "User",
        backref=db.backref("notifications", lazy=True, cascade="all, delete-orphan"),
    )

    @classmethod
    def findByID(cls, notification_id: int):
        return db.session.get(cls, notification_id)

    @classmethod
    def create_notification(
        cls,
        user_id: int,
        title: str,
        message: str,
        notif_type: str = "General",
        commit: bool = True,
    ):
        notif = cls(
            userID=user_id,
            title=title.strip()[:150],
            message=message.strip(),
            notifType=notif_type,
            isRead=False,
            createdAt=_utc_now(),
        )
        db.session.add(notif)
        if commit:
            db.session.commit()
        return notif

    @classmethod
    def get_for_user(cls, user_id: int, unread_only: bool = False, limit: int = 10):
        query = cls.query.filter_by(userID=user_id)
        if unread_only:
            query = query.filter_by(isRead=False)
        return query.order_by(cls.createdAt.desc()).limit(limit).all()

    @classmethod
    def count_unread(cls, user_id: int) -> int:
        return cls.query.filter_by(userID=user_id, isRead=False).count()

    def mark_as_read(self, commit: bool = True) -> None:
        self.isRead = True
        if commit:
            db.session.commit()

    @classmethod
    def mark_all_read(cls, user_id: int) -> None:
        cls.query.filter_by(userID=user_id, isRead=False).update({"isRead": True})
        db.session.commit()

    def __repr__(self) -> str:
        return f"<Notification {self.notificationID}: User={self.userID} Read={self.isRead}>"