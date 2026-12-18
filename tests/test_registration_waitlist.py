from datetime import date, timedelta
from extensions import db
from models.event import Event
from models.registration_ticket import EventRegistration, DigitalTicket
from models.user_club import User
from services.qr_service import is_valid_payload_format


def _login(client, email, password="123456"):
    return client.post(
        "/login",
        data={"university_email": email, "password": password},
        follow_redirects=True,
    )


def _create_event(app, club_id, title="AI Workshop", max_capacity=2):
    with app.app_context():
        ev = Event(
            clubID=club_id,
            title=title,
            description="Hands-on campus event.",
            category="Workshop",
            eventDate=date.today() + timedelta(days=5),
            timeSlot="14:00 - 16:00",
            venueLocation="Hall A",
            maxCapacity=max_capacity,
            availableSeats=max_capacity,
            status="Published",
        )
        db.session.add(ev)
        db.session.commit()
        return ev.eventID


def _create_student(app, name, email):
    with app.app_context():
        u = User(fullName=name, universityEmail=email, role="Student")
        u.set_password("123456")
        db.session.add(u)
        db.session.commit()
        return u.userID


def test_registration_issues_qr_ticket_and_decrements_seat(client, app, seed_users):
    """FR-06 & FR-07: Registering decrements available seats and issues a unique QR ticket."""
    event_id = _create_event(app, seed_users["club_id"], max_capacity=2)
    _login(client, "student@zewailcity.edu.eg")

    res = client.post(f"/events/{event_id}/register", follow_redirects=True)
    assert res.status_code == 200
    assert b"Registration confirmed" in res.data

    with app.app_context():
        ev = Event.query.get(event_id)
        assert ev.availableSeats == 1

        reg = EventRegistration.query.filter_by(
            userID=seed_users["student_id"],
            eventID=event_id,
        ).first()
        assert reg is not None
        assert reg.attendanceStatus == "Registered"
        assert reg.waitlistPosition == 0
        assert reg.ticket is not None
        assert is_valid_payload_format(reg.ticket.qrCodePayload)


def test_waitlist_and_auto_promotion_on_cancel(client, app, seed_users):
    """FR-06: Full event places second student on waitlist and promotes them on cancellation."""
    event_id = _create_event(app, seed_users["club_id"], title="Limited Lab", max_capacity=1)
    student2_id = _create_student(app, "Second Student", "student2@zewailcity.edu.eg")

    # Student 1 gets confirmed seat
    _login(client, "student@zewailcity.edu.eg")
    client.post(f"/events/{event_id}/register", follow_redirects=True)
    client.get("/logout")

    # Student 2 goes to waitlist position #1
    _login(client, "student2@zewailcity.edu.eg")
    res = client.post(f"/events/{event_id}/register", follow_redirects=True)
    assert b"waitlist" in res.data.lower()

    with app.app_context():
        reg1 = EventRegistration.query.filter_by(
            userID=seed_users["student_id"], eventID=event_id
        ).first()
        reg2 = EventRegistration.query.filter_by(
            userID=student2_id, eventID=event_id
        ).first()
        assert reg1.attendanceStatus == "Registered"
        assert reg2.attendanceStatus == "Waitlisted"
        assert reg2.waitlistPosition == 1
        assert reg2.ticket is None
        reg1_id = reg1.registrationID

    # Student 1 cancels -> Student 2 is auto-promoted with a QR ticket
    client.get("/logout")
    _login(client, "student@zewailcity.edu.eg")
    client.post(f"/registrations/{reg1_id}/cancel", follow_redirects=True)

    with app.app_context():
        reg1 = EventRegistration.query.get(reg1_id)
        reg2 = EventRegistration.query.filter_by(
            userID=student2_id, eventID=event_id
        ).first()
        ev = Event.query.get(event_id)
        assert reg1.attendanceStatus == "Cancelled"
        assert reg2.attendanceStatus == "Registered"
        assert reg2.waitlistPosition == 0
        assert reg2.ticket is not None
        assert ev.availableSeats == 0
