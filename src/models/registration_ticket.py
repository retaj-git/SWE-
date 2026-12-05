
from datetime import datetime
from extensions import db


class EventRegistration(db.Model):
    __tablename__ = "registrations"

    registrationID = db.Column(
        db.Integer,
        primary_key=True,
        autoincrement=True
    )

    userID = db.Column(
        db.Integer,
        db.ForeignKey("users.userID"),
        nullable=False
    )

    eventID = db.Column(
        db.Integer,
        db.ForeignKey("events.eventID"),
        nullable=False
    )

    registrationDate = db.Column(
        db.DateTime,
        nullable=False,
        default=datetime.utcnow
    )

    attendanceStatus = db.Column(
        db.String(20),
        nullable=False,
        default="Registered"
    )

    waitlistPosition = db.Column(
        db.Integer,
        nullable=False,
        default=0
    )


class DigitalTicket(db.Model):
    __tablename__ = "tickets"

    ticketID = db.Column(
        db.Integer,
        primary_key=True,
        autoincrement=True
    )

    registrationID = db.Column(
        db.Integer,
        db.ForeignKey("registrations.registrationID"),
        nullable=False,
        unique=True
    )

    qrCodePayload = db.Column(
        db.String(255),
        nullable=False,
        unique=True
    )

    issuanceTimestamp = db.Column(
        db.DateTime,
        nullable=False,
        default=datetime.utcnow
    )

    isUsed = db.Column(
        db.Boolean,
        nullable=False,
        default=False
    )
