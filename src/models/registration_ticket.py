from datetime import datetime
from extensions import db
from services.qr_service import generate_qr_payload


class EventRegistration(db.Model):
    __tablename__ = "registrations"

    registrationID = db.Column(db.Integer, primary_key=True, autoincrement=True)
    userID = db.Column(db.Integer, db.ForeignKey("users.userID", ondelete="CASCADE"), nullable=False)
    eventID = db.Column(db.Integer, db.ForeignKey("events.eventID", ondelete="CASCADE"), nullable=False)
    registrationDate = db.Column(db.DateTime, nullable=False, default=datetime.now)
    attendanceStatus = db.Column(db.String(20), nullable=False, default="Registered")  # Registered, Waitlisted, Present, Cancelled
    waitlistPosition = db.Column(db.Integer, nullable=False, default=0)
    checkedInBy = db.Column(db.Integer, db.ForeignKey("users.userID", ondelete="SET NULL"), nullable=True)
    checkedInAt = db.Column(db.DateTime, nullable=True)

    user = db.relationship("User", foreign_keys=[userID], backref=db.backref("registrations", lazy=True))
    checked_in_staff = db.relationship("User", foreign_keys=[checkedInBy])
    event = db.relationship("Event", backref=db.backref("registrations", lazy=True))
    ticket = db.relationship(
        "DigitalTicket",
        backref="registration",
        uselist=False,
        cascade="all, delete-orphan",
    )

    def markManualPresent(self, staff_user_id: int) -> None:
        """FR-10: Manually mark registered student present with staff audit trail."""
        self.attendanceStatus = "Present"
        self.checkedInBy = staff_user_id
        self.checkedInAt = datetime.now()
        if self.ticket:
            self.ticket.isUsed = True
        db.session.commit()

    def save(self) -> None:
        db.session.add(self)
        db.session.commit()

    def __repr__(self) -> str:
        return f"<EventRegistration {self.registrationID}: User={self.userID} Event={self.eventID} ({self.attendanceStatus})>"


class DigitalTicket(db.Model):
    __tablename__ = "tickets"

    ticketID = db.Column(db.Integer, primary_key=True, autoincrement=True)
    registrationID = db.Column(
        db.Integer,
        db.ForeignKey("registrations.registrationID", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    qrCodePayload = db.Column(db.String(255), nullable=False, unique=True)
    issuanceTimestamp = db.Column(db.DateTime, nullable=False, default=datetime.now)
    isUsed = db.Column(db.Boolean, nullable=False, default=False)

    @staticmethod
    def generatePayload(event_id: int, user_id: int) -> str:
        """Generate a unique, tamper-resistant QR payload string via qr_service (FR-07 / FR-09)."""
        return generate_qr_payload(event_id, user_id)

    @classmethod
    def validateQRPayload(cls, payload: str):
        """Find a DigitalTicket matching the scanned QR payload (FR-09)."""
        if not payload or not payload.strip():
            return None
        return cls.query.filter_by(qrCodePayload=payload.strip()).first()

    def markTicketUsed(self, staff_user_id: int = None) -> None:
        """Mark the ticket as used and update attendee status to Present (FR-09)."""
        self.isUsed = True
        if self.registration:
            self.registration.attendanceStatus = "Present"
            self.registration.checkedInAt = datetime.now()
            if staff_user_id is not None:
                self.registration.checkedInBy = staff_user_id
        db.session.commit()

    def save(self) -> None:
        db.session.add(self)
        db.session.commit()

    def __repr__(self) -> str:
        return f"<DigitalTicket {self.ticketID}: Used={self.isUsed}>"