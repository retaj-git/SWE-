from datetime import datetime
from sqlalchemy import func
from extensions import db


class EventFeedback(db.Model):
    __tablename__ = "event_feedback"
    __table_args__ = (
        db.UniqueConstraint("eventID", "userID", name="uq_event_user_feedback"),
    )

    feedbackID = db.Column(db.Integer, primary_key=True, autoincrement=True)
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
    submittedAt = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    event = db.relationship(
        "Event",
        backref=db.backref("feedbacks", lazy=True, cascade="all, delete-orphan"),
    )
    user = db.relationship(
        "User",
        backref=db.backref("event_feedbacks", lazy=True, cascade="all, delete-orphan"),
    )

    @classmethod
    def get_for_event(cls, event_id):
        return (
            cls.query.filter_by(eventID=event_id)
            .order_by(cls.submittedAt.desc())
            .all()
        )

    @classmethod
    def find_by_event_and_user(cls, event_id, user_id):
        return cls.query.filter_by(eventID=event_id, userID=user_id).first()

    @classmethod
    def get_event_summary(cls, event_id):
        avg_val, total_count = (
            db.session.query(func.avg(cls.rating), func.count(cls.feedbackID))
            .filter(cls.eventID == event_id)
            .first()
        )
        return {
            "average_rating": round(float(avg_val), 2) if avg_val is not None else 0.0,
            "total_reviews": int(total_count or 0),
        }

    @classmethod
    def get_summaries_for_events(cls, event_ids):
        if not event_ids:
            return {}
        rows = (
            db.session.query(
                cls.eventID,
                func.avg(cls.rating),
                func.count(cls.feedbackID),
            )
            .filter(cls.eventID.in_(event_ids))
            .group_by(cls.eventID)
            .all()
        )
        return {
            ev_id: {
                "average_rating": round(float(avg_val), 2) if avg_val is not None else 0.0,
                "total_reviews": int(cnt or 0),
            }
            for ev_id, avg_val, cnt in rows
        }

    @classmethod
    def submit_feedback(cls, event_id, user_id, rating, comment=""):
        rating_int = int(rating)
        if rating_int < 1 or rating_int > 5:
            raise ValueError("Rating must be between 1 and 5.")

        existing = cls.find_by_event_and_user(event_id, user_id)
        if existing:
            return existing, "already_submitted"

        entry = cls(
            eventID=event_id,
            userID=user_id,
            rating=rating_int,
            comment=(comment or "").strip() or None,
        )
        db.session.add(entry)
        db.session.commit()
        return entry, "created"