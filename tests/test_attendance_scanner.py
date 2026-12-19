from datetime import date, timedelta
from extensions import db
from models.user_club import User
from models.event import Event
from models.registration_ticket import EventRegistration


def login(client, email, password="123456"):
    return client.post(
        "/login",
        data={"university_email": email, "password": password},
        follow_redirects=False,
    )


def _seed_event_with_student(app, client, seed_users, title="Robotics Workshop"):
    with app.app_context():
        ev = Event(
            clubID=seed_users["club_id"],
            title=title,
            description="Hardware lab session",
            category="Workshop",
            eventDate=date.today() + timedelta(days=1),
            timeSlot="11:00 - 13:00",
            venueLocation="Lab 101",
            maxCapacity=10,
            availableSeats=10,
            status="Published",
        )
        db.session.add(ev)
        db.session.commit()
        event_id = ev.eventID

    login(client, "student@zewailcity.edu.eg")
    client.post(f"/events/{event_id}/register", follow_redirects=True)
    client.get("/logout")

    with app.app_context():
        reg = EventRegistration.query.filter_by(
            userID=seed_users["student_id"], eventID=event_id
        ).first()
        return event_id, reg.registrationID, reg.ticket.qrCodePayload


def test_qr_scan_valid_and_duplicate_rejection_fr09(app, client, seed_users):
    event_id, _, payload = _seed_event_with_student(app, client, seed_users)

    login(client, "leader@zewailcity.edu.eg")

    # Scanner page loads with Manual Check-In tab
    page = client.get("/scanner")
    assert page.status_code == 200
    assert b"Manual Check-In" in page.data

    # Invalid payload returns 404
    bad_res = client.post("/api/scan-ticket", json={"qr_payload": "ZCHUB-FAKE-TOKEN"})
    assert bad_res.status_code == 404
    assert bad_res.get_json()["status"] == "invalid"

    # First valid scan succeeds (200)
    ok_res = client.post("/api/scan-ticket", json={"qr_payload": payload, "event_id": event_id})
    assert ok_res.status_code == 200
    assert ok_res.get_json()["status"] == "valid"

    # Duplicate scan must be blocked (409)
    dup_res = client.post("/api/scan-ticket", json={"qr_payload": payload, "event_id": event_id})
    assert dup_res.status_code == 409
    assert dup_res.get_json()["status"] == "duplicate"


def test_manual_checkin_search_and_mark_present_fr10(app, client, seed_users):
    event_id, reg_id, _ = _seed_event_with_student(app, client, seed_users, title="AI Seminar")

    with app.app_context():
        other_leader = User(
            fullName="Other Club Leader",
            universityEmail="other_scan_leader@zewailcity.edu.eg",
            role="ClubLeader",
            isFirstLogin=False,
        )
        other_leader.set_password("123456")
        db.session.add(other_leader)
        db.session.commit()

    # Unauthorized club leader cannot manually check in another club's attendee
    login(client, "other_scan_leader@zewailcity.edu.eg")
    unauth = client.post("/api/manual-checkin", json={"registration_id": reg_id})
    assert unauth.status_code == 403
    client.get("/logout")

    # Owning Club Leader searches by student ID and by name
    login(client, "leader@zewailcity.edu.eg")
    by_id = client.get(f"/api/manual-checkin/search?q={seed_users['student_id']}&event_id={event_id}")
    assert by_id.status_code == 200
    results = by_id.get_json()["results"]
    assert len(results) == 1
    assert results[0]["registration_id"] == reg_id

    by_name = client.get(f"/api/manual-checkin/search?q=Test Student&event_id={event_id}")
    assert len(by_name.get_json()["results"]) == 1

    # Mark student Present manually
    checkin = client.post("/api/manual-checkin", json={"registration_id": reg_id})
    assert checkin.status_code == 200
    assert checkin.get_json()["status"] == "valid"

    # Second manual check-in triggers duplicate warning (409)
    dup = client.post("/api/manual-checkin", json={"registration_id": reg_id})
    assert dup.status_code == 409
    assert dup.get_json()["status"] == "duplicate"

    with app.app_context():
        reg = EventRegistration.findByID(reg_id)
        assert reg.attendanceStatus == "Present"
        assert reg.ticket.isUsed is True