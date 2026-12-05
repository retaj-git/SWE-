from datetime import datetime
from extensions import db


class Event(db.Model):
    __tablename__ = "events"

    eventID = db.Column(db.Integer, primary_key=True, autoincrement=True)
    clubID = db.Column(db.Integer, db.ForeignKey("clubs.clubID"), nullable=False)
    title = db.Column(db.String(150), nullable=False)
    description = db.Column(db.Text, nullable=False)
    category = db.Column(db.String(50), nullable=False, default="General")
    eventDate = db.Column(db.Date, nullable=False, index=True)
    timeSlot = db.Column(db.String(50), nullable=False)  # Format: "HH:MM - HH:MM"
    venueLocation = db.Column(db.String(100), nullable=False)
    maxCapacity = db.Column(db.Integer, nullable=False)
    availableSeats = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="Published")  # Scheduled, Published, Completed, Cancelled
    posterImagePath = db.Column(db.String(255), nullable=True)

    club = db.relationship("StudentClub", backref=db.backref("events", lazy=True))

    def checkSeatAvailability(self) -> bool:
        return self.availableSeats > 0 and self.status == "Published"

    def decrementSeats(self) -> bool:
        if self.availableSeats <= 0:
            return False
        self.availableSeats -= 1
        return True

    def incrementSeats(self) -> bool:
        if self.availableSeats >= self.maxCapacity:
            return False
        self.availableSeats += 1
        return True

    @staticmethod
    def _parse_time_slot(time_slot: str):
        """Parse 'HH:MM - HH:MM' into (start_time, end_time) for overlap checks."""
        try:
            parts = [p.strip() for p in time_slot.split("-")]
            if len(parts) != 2:
                return None, None
            start = datetime.strptime(parts[0], "%H:%M").time()
            end = datetime.strptime(parts[1], "%H:%M").time()
            return start, end
        except ValueError:
            return None, None

    @classmethod
    def isVenueBooked(cls, venue: str, event_date, time_slot: str, exclude_event_id: int = None) -> bool:
        """Check if the same venue is already booked on the same date and overlapping time slot (FR-04)."""
        query = cls.query.filter(
            db.func.lower(cls.venueLocation) == venue.strip().lower(),
            cls.eventDate == event_date,
            cls.status == "Published",
        )
        if exclude_event_id is not None:
            query = query.filter(cls.eventID != exclude_event_id)

        existing_events = query.all()
        new_start, new_end = cls._parse_time_slot(time_slot)

        for ev in existing_events:
            old_start, old_end = cls._parse_time_slot(ev.timeSlot)
            if new_start and new_end and old_start and old_end:
                # Overlap condition: start1 < end2 AND end1 > start2
                if new_start < old_end and new_end > old_start:
                    return True
            elif ev.timeSlot.strip().lower() == time_slot.strip().lower():
                return True

        return False

    def save(self) -> None:
        db.session.add(self)
        db.session.commit()

    def __repr__(self) -> str:
        return f"<Event {self.eventID}: {self.title!r}>"