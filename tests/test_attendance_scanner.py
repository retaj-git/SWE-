from datetime import date, timedelta
from extensions import db
from models.event import Event
from models.registration_ticket import EventRegistration, DigitalTicket
from services.qr_service import generate_qr_image_bytes, generate_qr_data_uri


def _login(client, email, password="123456"):
    return client.post(
        "/login",
        data={"university_email": email, "password": password},
        follow_redirects=True,
    )


def _setup_registered_student(app, club_id, student_id):
    with app.app_context():
        ev = Event(
            clubID=club_id,
            title="Robotics Check-In",
            description="Scanner test event.",
            category="Tech",
            eventDate=date.today() + timedelta(days=3),
            timeSlot="10:00 - 12:00",
            venueLocation="Auditorium",
            maxCapacity=10,
            availableSeats=9,
            status="Published",
        )
        db.session.add(ev)
        db.session.flush()

        reg = EventRegistration(
            userID=student_id,
            eventID=ev.eventID,
            attendanceStatus="Registered",
            waitlistPosition=0,
        )
        db.session.add(reg)
        db.session.flush()

        payload = DigitalTicket.generatePayload(ev.eventID, student_id)
        ticket = DigitalTicket(
            registrationID=reg.registrationID,
            qrCodePayload=payload,
            isUsed=False,
        )
        db.session.add(ticket)
        db.session.commit()
        return ev.eventID, reg.registrationID, payload


def test_qr_service_renders_valid_png(app):
    """FR-09: qr_service generates PNG bytes and base64 data URI."""
    payload = "ZCHUB-EVT1-USR3-ABCDEF1234567890"
    png_bytes = generate_qr_image_bytes(payload)
    assert png_bytes.startswith(b"\x89PNG")
    data_uri = generate_qr_data_uri(payload)
    assert data_uri.startswith("data:image/png;base64,")


def test_qr_scan_valid_duplicate_and_invalid(client, app, seed_users):
    """FR-09: Valid scan returns 200, duplicate returns 409, invalid returns 404."""
    event_id, reg_id, payload = _setup_registered_student(
        app, seed_users["club_id"], seed_users["student_id"]
    )
    _login(client, "leader@zewailcity.edu.eg")

    # Scanner page loads with tabs
    page = client.get("/scanner")
    assert page.status_code == 200
    assert b"Manual Check-In" in page.data

    # First scan -> 200 valid
    res1 = client.post(
        "/api/scan-ticket",
        json={"qr_payload": payload, "event_id": event_id},
    )
    assert res1.status_code == 200
    assert res1.get_json()["status"] == "valid"

    with app.app_context():
        reg = EventRegistration.query.get(reg_id)
        assert reg.attendanceStatus == "Present"
        assert reg.checkedInBy == seed_users["leader_id"]
        assert reg.checkedInAt is not None
        assert reg.ticket.isUsed is True

    # Replay/duplicate scan -> 409 duplicate
    res2 = client.post(
        "/api/scan-ticket",
        json={"qr_payload": payload, "event_id": event_id},
    )
    assert res2.status_code == 409
    assert res2.get_json()["status"] == "duplicate"

    # Unknown payload -> 404 invalid
    res3 = client.post(
        "/api/scan-ticket",
        json={"qr_payload": "ZCHUB-FAKE-CODE-00000000"},
    )
    assert res3.status_code == 404
    assert res3.get_json()["status"] == "invalid"


def test_manual_attendee_search_and_checkin(client, app, seed_users):
    """FR-10: Search registered attendees by email/name/ID and mark Present manually."""
    event_id, reg_id, _ = _setup_registered_student(
        app, seed_users["club_id"], seed_users["student_id"]
    )
    _login(client, "leader@zewailcity.edu.eg")

    # Search by email fragment
    search_res = client.get(f"/api/event-attendees?event_id={event_id}&q=student@zewailcity")
    assert search_res.status_code == 200
    attendees = search_res.get_json()["attendees"]
    assert len(attendees) == 1
    assert attendees[0]["registration_id"] == reg_id
    assert attendees[0]["status"] == "Registered"

    # Search by user ID
    search_by_id = client.get(f"/api/event-attendees?event_id={event_id}&q={seed_users['student_id']}")
    assert len(search_by_id.get_json()["attendees"]) == 1

    # Manual check-in -> 200 valid with staff audit trail
    manual_res = client.post("/api/manual-checkin", json={"registration_id": reg_id})
    assert manual_res.status_code == 200
    assert manual_res.get_json()["status"] == "valid"

    with app.app_context():
        reg = EventRegistration.query.get(reg_id)
        assert reg.attendanceStatus == "Present"
        assert reg.checkedInBy == seed_users["leader_id"]
        assert reg.checkedInAt is not None
        assert reg.ticket.isUsed is True

    # Repeat manual check-in -> 409 duplicate
    repeat_res = client.post("/api/manual-checkin", json={"registration_id": reg_id})
    assert repeat_res.status_code == 409
    assert repeat_res.get_json()["status"] == "duplicate"
