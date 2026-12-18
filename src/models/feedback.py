
from datetime import datetime
from extensions import db


class EventFeedback(db.Model):
    """FR-20: Post-event 1-5 star ratings and feedback from verified attendees."""

    __tablename__ = "event_feedback"

    feedbackID = db.Column(
        db.Integer,
        primary_key=True,
        autoincrement=True,
    )

    eventID = db.Column(
        db.Integer,
        db.ForeignKey("events.eventID", ondelete="CASCADE"),
        nullable=False,
    )

    userID = db.Column(
        db.Integer,
        db.ForeignKey("users.userID", ondelete="CASCADE"),
        nullable=False,
    )

    rating = db.Column(db.Integer, nullable=False)
    comment = db.Column(db.Text, nullable=True)

    submittedAt = db.Column(
        db.DateTime,
        nullable=False,
        default=datetime.now,
    )

    event = db.relationship(
        "Event",
        backref=db.backref(
            "feedback_entries",
            lazy=True,
            cascade="all, delete-orphan",
        ),
    )

    user = db.relationship(
        "User",
        backref=db.backref("feedback_entries", lazy=True),
    )

    __table_args__ = (
        db.UniqueConstraint(
            "eventID",
            "userID",
            name="uq_event_user_feedback",
        ),
        db.CheckConstraint(
            "rating >= 1 AND rating <= 5",
            name="check_feedback_rating",
        ),
    )

    def save(self) -> None:
        db.session.add(self)
        db.session.commit()

    def __repr__(self) -> str:
        return (
            f"<EventFeedback {self.feedbackID}: "
            f"Event={self.eventID} "
            f"User={self.userID} "
            f"Rating={self.rating}>"
        )
