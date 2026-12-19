from datetime import date, timedelta
from extensions import db
from models.user_club import User
from models.event import Event
from models.registration_ticket import EventRegistration, DigitalTicket
from services.qr_service import parse_qr_payload


def login(client, email, password="123456"):
    return client.post(
        "/login",
        data={"university_email": email, "password": password},
        follow_redirects=False,
    )


def test_registration_capacity_qr_ticket_and_fifo_waitlist_fr06_fr07_fr08(app, client, seed_users):
    with app.app_context():
        ev = Event(
            clubID=seed_users["club_id"],
            title="Cloud Architecture Lab",
            description="Deep dive into containers",
            category="Tech",
            eventDate=date.today() + timedelta(days=4),
            timeSlot="13:00 - 15:00",
            venueLocation="Hall C",
            maxCapacity=1,
            availableSeats=1,
            status="Published",
        )
        s2 = User(fullName="Student Two", universityEmail="s2@zewailcity.edu.eg", role="Student")
        s2.set_password("123456")
        s3 = User(fullName="Student Three", universityEmail="s3@zewailcity.edu.eg", role="Student")
        s3.set_password("123456")
        db.session.add_all([ev, s2, s3])
        db.session.commit()
        event_id, s2_id, s3_id = ev.eventID, s2.userID, s3.userID

    # Student 1 claims the single seat and gets a valid QR ticket
    login(client, "student@zewailcity.edu.eg")
    res1 = client.post(f"/events/{event_id}/register", follow_redirects=True)
    assert res1.status_code == 200
    assert b"Registration confirmed" in res1.data

    # Duplicate registration by Student 1 is blocked
    dup_reg = client.post(f"/events/{event_id}/register", follow_redirects=True)
    assert b"already registered" in dup_reg.data.lower()

    with app.app_context():
        ev = Event.findByID(event_id)
        assert ev.availableSeats == 0
        reg1 = EventRegistration.query.filter_by(userID=seed_users["student_id"], eventID=event_id).first()
        assert reg1.ticket is not None
        parsed = parse_qr_payload(reg1.ticket.qrCodePayload)
        assert parsed is not None
        assert parsed["event_id"] == event_id
        assert parsed["user_id"] == seed_users["student_id"]
        reg1_id = reg1.registrationID

    # Student 2 & Student 3 join FIFO waitlist (#1 and #2)
    client.get("/logout")
    login(client, "s2@zewailcity.edu.eg")
    client.post(f"/events/{event_id}/register", follow_redirects=True)
    client.get("/logout")

    login(client, "s3@zewailcity.edu.eg")
    client.post(f"/events/{event_id}/register", follow_redirects=True)
    client.get("/logout")

    with app.app_context():
        r2 = EventRegistration.query.filter_by(userID=s2_id, eventID=event_id).first()
        r3 = EventRegistration.query.filter_by(userID=s3_id, eventID=event_id).first()
        assert r2.attendanceStatus == "Waitlisted" and r2.waitlistPosition == 1
        assert r3.attendanceStatus == "Waitlisted" and r3.waitlistPosition == 2

    # Student 1 cancels -> Student 2 auto-promoted with QR ticket, Student 3 shifts to #1
    login(client, "student@zewailcity.edu.eg")
    client.post(f"/registrations/{reg1_id}/cancel", follow_redirects=True)

    with app.app_context():
        r2 = EventRegistration.query.filter_by(userID=s2_id, eventID=event_id).first()
        r3 = EventRegistration.query.filter_by(userID=s3_id, eventID=event_id).first()
        assert r2.attendanceStatus == "Registered"
        assert r2.waitlistPosition == 0
        assert r2.ticket is not None
        assert DigitalTicket.validateQRPayload(r2.ticket.qrCodePayload) is not None
        assert r3.attendanceStatus == "Waitlisted"
        assert r3.waitlistPosition == 1