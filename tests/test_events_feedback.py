from datetime import date, timedelta
from extensions import db
from models.user_club import User
from models.event import Event
from models.registration_ticket import EventRegistration, DigitalTicket
from models.notification import Notification
import services.email_service as email_service


def login(client, email, password="123456"):
    return client.post(
        "/login",
        data={"university_email": email, "password": password},
        follow_redirects=False,
    )


def _create_event(club_id, title="AI Workshop", capacity=1):
    ev = Event(
        clubID=club_id,
        title=title,
        description="Hands-on session",
        category="Workshop",
        eventDate=date.today() + timedelta(days=3),
        timeSlot="14:00 - 16:00",
        venueLocation="Hall A",
        maxCapacity=capacity,
        availableSeats=capacity,
        status="Published",
    )
    db.session.add(ev)
    db.session.commit()
    return ev.eventID


def test_event_creation_and_venue_conflict_check_fr04(app, client, seed_users):
    login(client, "leader@zewailcity.edu.eg")
    target_date = (date.today() + timedelta(days=5)).isoformat()

    res1 = client.post(
        "/events/create",
        data={
            "club_id": seed_users["club_id"],
            "title": "Python Bootcamp",
            "description": "Intro to Flask and SQLAlchemy",
            "category": "Workshop",
            "venue_location": "Room 201",
            "event_date": target_date,
            "start_time": "14:00",
            "end_time": "16:00",
            "max_capacity": "30",
        },
        follow_redirects=True,
    )
    assert res1.status_code == 200
    assert b"published successfully!" in res1.data

    conflict_res = client.post(
        "/events/create",
        data={
            "club_id": seed_users["club_id"],
            "title": "Overlapping Talk",
            "description": "Should fail due to venue clash",
            "category": "Tech",
            "venue_location": "Room 201",
            "event_date": target_date,
            "start_time": "15:00",
            "end_time": "17:00",
            "max_capacity": "20",
        },
        follow_redirects=True,
    )
    assert b"Venue Conflict" in conflict_res.data

    ok_res = client.post(
        "/events/create",
        data={
            "club_id": seed_users["club_id"],
            "title": "Evening Seminar",
            "description": "Starts right after previous event ends",
            "category": "Academic",
            "venue_location": "Room 201",
            "event_date": target_date,
            "start_time": "16:00",
            "end_time": "18:00",
            "max_capacity": "25",
        },
        follow_redirects=True,
    )
    assert b"published successfully!" in ok_res.data


def test_events_feed_search_and_filtering_fr05(app, client, seed_users):
    with app.app_context():
        _create_event(seed_users["club_id"], title="Robotics Expo", capacity=40)
        sports_ev = Event(
            clubID=seed_users["club_id"],
            title="Football Cup",
            description="Annual campus tournament",
            category="Sports",
            eventDate=date.today() + timedelta(days=2),
            timeSlot="10:00 - 12:00",
            venueLocation="Main Field",
            maxCapacity=50,
            availableSeats=50,
            status="Published",
        )
        db.session.add(sports_ev)
        db.session.commit()

    login(client, "student@zewailcity.edu.eg")

    search_res = client.get("/events?q=Robotics")
    assert search_res.status_code == 200
    assert b"Robotics Expo" in search_res.data
    assert b"Football Cup" not in search_res.data

    filter_res = client.get("/events?category=Sports")
    assert filter_res.status_code == 200
    assert b"Football Cup" in filter_res.data
    assert b"Robotics Expo" not in filter_res.data


def test_registration_waitlist_promotion_and_email_notifications(app, client, seed_users, monkeypatch):
    sent_emails = []

    def fake_send_email(to_email, subject, body, qr_payload=None):
        sent_emails.append({"to": to_email, "subject": subject, "body": body, "qr": qr_payload})
        return True

    monkeypatch.setattr(email_service, "send_email", fake_send_email)

    with app.app_context():
        event_id = _create_event(seed_users["club_id"], title="Quantum Lab", capacity=1)
        second_student = User(
            fullName="Second Student",
            universityEmail="second@zewailcity.edu.eg",
            role="Student",
            isFirstLogin=False,
        )
        second_student.set_password("123456")
        db.session.add(second_student)
        db.session.commit()
        second_id = second_student.userID

    login(client, "student@zewailcity.edu.eg")
    res1 = client.post(f"/events/{event_id}/register", follow_redirects=True)
    assert res1.status_code == 200
    assert any(e["to"] == "student@zewailcity.edu.eg" and e["qr"] for e in sent_emails)

    with app.app_context():
        reg1 = EventRegistration.query.filter_by(userID=seed_users["student_id"], eventID=event_id).first()
        assert reg1.attendanceStatus == "Registered"
        assert Notification.count_unread(seed_users["student_id"]) == 1
        reg1_id = reg1.registrationID

    client.get("/logout")
    login(client, "second@zewailcity.edu.eg")
    res2 = client.post(f"/events/{event_id}/register", follow_redirects=True)
    assert b"waitlist" in res2.data.lower()

    with app.app_context():
        reg2 = EventRegistration.query.filter_by(userID=second_id, eventID=event_id).first()
        assert reg2.attendanceStatus == "Waitlisted"
        assert reg2.waitlistPosition == 1

    client.get("/logout")
    login(client, "student@zewailcity.edu.eg")
    cancel_res = client.post(f"/registrations/{reg1_id}/cancel", follow_redirects=True)
    assert cancel_res.status_code == 200

    with app.app_context():
        reg2 = EventRegistration.query.filter_by(userID=second_id, eventID=event_id).first()
        assert reg2.attendanceStatus == "Registered"
        assert reg2.waitlistPosition == 0
        assert reg2.ticket is not None
        assert DigitalTicket.validateQRPayload(reg2.ticket.qrCodePayload) is not None
        promo_notifs = Notification.query.filter_by(userID=second_id, notifType="Waitlist").all()
        assert len(promo_notifs) == 2

    assert any(
        e["to"] == "second@zewailcity.edu.eg" and "Waitlist Promotion" in e["subject"] and e["qr"]
        for e in sent_emails
    )


def test_event_cancellation_rbac_ticket_invalidation_and_alerts(app, client, seed_users, monkeypatch):
    sent_emails = []
    monkeypatch.setattr(
        email_service,
        "send_email",
        lambda to_email, subject, body, qr_payload=None: sent_emails.append(
            {"to": to_email, "subject": subject, "body": body}
        ) or True,
    )

    with app.app_context():
        event_id = _create_event(seed_users["club_id"], title="Cybersec Meetup", capacity=5)
        other_leader = User(
            fullName="Other Leader",
            universityEmail="otherleader2@zewailcity.edu.eg",
            role="ClubLeader",
            isFirstLogin=False,
        )
        other_leader.set_password("123456")
        db.session.add(other_leader)
        db.session.commit()

    login(client, "student@zewailcity.edu.eg")
    client.post(f"/events/{event_id}/register", follow_redirects=True)

    with app.app_context():
        reg = EventRegistration.query.filter_by(userID=seed_users["student_id"], eventID=event_id).first()
        ticket_payload = reg.ticket.qrCodePayload

    assert client.post(f"/events/{event_id}/cancel", data={"cancellation_reason": "No auth"}).status_code == 403

    client.get("/logout")
    login(client, "otherleader2@zewailcity.edu.eg")
    assert client.post(f"/events/{event_id}/cancel", data={"cancellation_reason": "Wrong club"}).status_code == 403

    client.get("/logout")
    login(client, "leader@zewailcity.edu.eg")
    empty_res = client.post(f"/events/{event_id}/cancel", data={"cancellation_reason": ""}, follow_redirects=True)
    assert b"Please provide a cancellation reason" in empty_res.data

    ok_res = client.post(
        f"/events/{event_id}/cancel",
        data={"cancellation_reason": "Venue maintenance emergency"},
        follow_redirects=True,
    )
    assert ok_res.status_code == 200
    assert b"Venue maintenance emergency" in ok_res.data

    with app.app_context():
        event = Event.findByID(event_id)
        assert event.status == "Cancelled"
        assert event.cancellationReason == "Venue maintenance emergency"
        assert event.availableSeats == 0
        assert DigitalTicket.validateQRPayload(ticket_payload) is None
        reg = EventRegistration.query.filter_by(userID=seed_users["student_id"], eventID=event_id).first()
        assert reg.attendanceStatus == "Cancelled"
        cancel_notif = Notification.query.filter_by(userID=seed_users["student_id"], notifType="Cancellation").first()
        assert cancel_notif is not None
        assert "Venue maintenance emergency" in cancel_notif.message

    assert any(
        e["to"] == "student@zewailcity.edu.eg"
        and "Event Cancelled" in e["subject"]
        and "Venue maintenance emergency" in e["body"]
        for e in sent_emails
    )
def test_event_feedback_and_rating_system_fr20(app, client, seed_users):
    from models.feedback import EventFeedback

    with app.app_context():
        event_id = _create_event(seed_users["club_id"], title="UI/UX Design Sprint", capacity=5)
        absent_student = User(
            fullName="Absent Student",
            universityEmail="absent@zewailcity.edu.eg",
            role="Student",
        )
        absent_student.set_password("123456")
        db.session.add(absent_student)
        db.session.commit()

    # Both students register
    login(client, "student@zewailcity.edu.eg")
    client.post(f"/events/{event_id}/register", follow_redirects=True)
    client.get("/logout")

    login(client, "absent@zewailcity.edu.eg")
    client.post(f"/events/{event_id}/register", follow_redirects=True)
    client.get("/logout")

    with app.app_context():
        reg = EventRegistration.query.filter_by(
            userID=seed_users["student_id"], eventID=event_id
        ).first()
        reg_id = reg.registrationID

    # Club Leader marks only student@zewailcity.edu.eg as Present, then completes event
    login(client, "leader@zewailcity.edu.eg")
    assert client.post("/api/manual-checkin", json={"registration_id": reg_id}).status_code == 200
    complete_res = client.post(f"/events/{event_id}/complete", follow_redirects=True)
    assert complete_res.status_code == 200
    assert b"marked as Completed" in complete_res.data
    client.get("/logout")

    # Absent student (not Present) is blocked from submitting feedback (403)
    login(client, "absent@zewailcity.edu.eg")
    blocked = client.post(
        f"/events/{event_id}/feedback",
        data={"rating": "5", "comment": "I did not attend"},
        follow_redirects=False,
    )
    assert blocked.status_code == 403
    client.get("/logout")

    # Verified Present attendee receives feedback notification and submits 5-star review
    with app.app_context():
        fb_notif = Notification.query.filter_by(
            userID=seed_users["student_id"], notifType="Feedback"
        ).first()
        assert fb_notif is not None

    login(client, "student@zewailcity.edu.eg")

    # Out-of-range rating is rejected
    bad_rating = client.post(
        f"/events/{event_id}/feedback",
        data={"rating": "6", "comment": "Invalid star count"},
        follow_redirects=True,
    )
    assert b"valid star rating" in bad_rating.data

    # Valid 5-star feedback succeeds
    ok_fb = client.post(
        f"/events/{event_id}/feedback",
        data={"rating": "5", "comment": "Great workshop and clear examples!"},
        follow_redirects=True,
    )
    assert ok_fb.status_code == 200
    assert b"Great workshop and clear examples!" in ok_fb.data
    assert b"5.00 / 5.0" in ok_fb.data

    # Duplicate feedback submission does not create a second row
    dup_fb = client.post(
        f"/events/{event_id}/feedback",
        data={"rating": "3", "comment": "Second attempt"},
        follow_redirects=True,
    )
    assert b"already submitted feedback" in dup_fb.data

    with app.app_context():
        summary = EventFeedback.get_event_summary(event_id)
        assert summary["average_rating"] == 5.0
        assert summary["total_reviews"] == 1