from datetime import datetime
from sqlalchemy.orm import joinedload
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
    cancellationReason = db.Column(db.Text, nullable=True)  # FR-11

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

    @classmethod
    def claim_seat_atomic(cls, event_id: int) -> bool:
        """NFR-04: Atomically decrement availableSeats only if Published and seats > 0."""
        updated_rows = (
            db.session.query(cls)
            .filter(
                cls.eventID == event_id,
                cls.status == "Published",
                cls.availableSeats > 0,
            )
            .update({cls.availableSeats: cls.availableSeats - 1}, synchronize_session="fetch")
        )
        return updated_rows == 1

    def markCancelled(self, reason: str, commit: bool = False) -> None:
        """FR-11: Transition event to Cancelled and store the reason."""
        self.status = "Cancelled"
        self.cancellationReason = reason.strip()
        self.availableSeats = 0
        if commit:
            db.session.commit()

    @classmethod
    def findByID(cls, event_id: int):
        return db.session.get(cls, event_id)

    @classmethod
    def get_published_events(
        cls,
        search: str = "",
        category: str = "",
        club_id: str = "",
        date_filter: str = "upcoming",
        today=None,
        week_end=None,
    ):
        """FR-05 & NFR-01: Eager-load clubs to avoid N+1 queries under high concurrency."""
        query = cls.query.options(joinedload(cls.club)).filter_by(status="Published")

        if search:
            pattern = f"%{search}%"
            query = query.filter(
                db.or_(
                    cls.title.ilike(pattern),
                    cls.description.ilike(pattern),
                    cls.venueLocation.ilike(pattern),
                )
            )

        if category:
            query = query.filter(cls.category == category)

        if club_id.isdigit():
            query = query.filter(cls.clubID == int(club_id))

        if today is not None:
            if date_filter == "upcoming":
                query = query.filter(cls.eventDate >= today)
            elif date_filter == "this_week" and week_end is not None:
                query = query.filter(cls.eventDate.between(today, week_end))
            elif date_filter == "past":
                query = query.filter(cls.eventDate < today)

        return query.order_by(cls.eventDate.asc(), cls.timeSlot.asc()).all()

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