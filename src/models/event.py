from extensions import db

from datetime import datetime
from .models import db

class Event(db.Model):
    __tablename__ = "events"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(160), nullable=False)
    description = db.Column(db.Text, nullable=False)
    category = db.Column(db.String(80), nullable=False)
    event_date = db.Column(db.Date, nullable=False, index=True)
    start_time = db.Column(db.Time, nullable=False)
    end_time = db.Column(db.Time, nullable=False)
    venue_location = db.Column(db.String(180), nullable=False)
    max_capacity = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(30), default="DRAFT", nullable=False)
    poster_filename = db.Column(db.String(255))
    club_id = db.Column(db.Integer, db.ForeignKey("student_clubs.id"), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    club = db.relationship("StudentClub", foreign_keys=[club_id])

    @property
    def registered_count(self):
        from .registration_ticket import EventRegistration

        return EventRegistration.query.filter_by(
            event_id=self.id,
            status="REGISTERED"
        ).count()

    @property
    def remaining_seats(self):
        return max(0, self.max_capacity - self.registered_count)

    def checkSeatAvailability(self):
        return self.remaining_seats > 0

    def decrementSeats(self):
        if not self.checkSeatAvailability():
            raise ValueError("No seats are available.")

        return self.remaining_seats - 1

    def incrementSeats(self):
        return min(self.max_capacity, self.remaining_seats + 1)

    @staticmethod
    def isVenueBooked(venue, event_date, start_time, end_time, exclude_event_id=None):
        query = Event.query.filter(
            db.func.lower(Event.venue_location) == venue.strip().lower(),
            Event.event_date == event_date,
            Event.status == "PUBLISHED",
            Event.start_time < end_time,
            Event.end_time > start_time
        )

        if exclude_event_id is not None:
            query = query.filter(Event.id != exclude_event_id)

        return query.first() is not None

    def __repr__(self):
        return f"<Event {self.title!r}>"
