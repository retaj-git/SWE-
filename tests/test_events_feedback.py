
from datetime import date, timedelta

import pytest
from sqlalchemy.exc import IntegrityError

from extensions import db
from models.event import Event
from models.registration_ticket import EventRegistration
from models.feedback import EventFeedback


def _login(client, email, password="123456"):
    return client.post(
        "/login",
        data={
            "university_email": email,
            "password": password
        },
        follow_redirects=True,
    )


def _create_event_with_reg(
    app,
    club_id,
    student_id,
    status="Registered"
):
    with app.app_context():
        ev = Event(
            clubID=club_id,
            title="Annual Hackathon",
            description="Feedback test event.",
            category="Tech",
            eventDate=date.today() + timedelta(days=2),
            timeSlot="09:00 - 17:00",
            venueLocation="Innovation Hub",
            maxCapacity=50,
            availableSeats=49,
            status="Published",
        )

        db.session.add(ev)
        db.session.flush()

        reg = EventRegistration(
            userID=student_id,
            eventID=ev.eventID,
            attendanceStatus=status,
            waitlistPosition=0,
        )

        db.session.add(reg)
        db.session.commit()

        return ev.eventID


def test_non_present_attendee_cannot_submit_feedback(
    client,
    app,
    seed_users
):
    """FR-20: Non-present attendees cannot submit feedback."""

    event_id = _create_event_with_reg(
        app,
        seed_users["club_id"],
        seed_users["student_id"],
        status="Registered"
    )

    _login(client, "student@zewailcity.edu.eg")

    res = client.post(
        f"/events/{event_id}/feedback",
        data={
            "rating": "5",
            "comment": "Trying early!"
        },
        follow_redirects=True,
    )

    assert res.status_code == 200
    assert b"Only verified attendees" in res.data

    with app.app_context():
        assert EventFeedback.query.filter_by(
            eventID=event_id
        ).count() == 0


def test_verified_attendee_submits_and_updates_feedback(
    client,
    app,
    seed_users
):
    """FR-20: Verified attendees can submit and update feedback."""

    event_id = _create_event_with_reg(
        app,
        seed_users["club_id"],
        seed_users["student_id"],
        status="Present"
    )

    _login(client, "student@zewailcity.edu.eg")

    bad_res = client.post(
        f"/events/{event_id}/feedback",
        data={
            "rating": "7",
            "comment": "Too high"
        },
        follow_redirects=True,
    )

    assert b"between 1 and 5" in bad_res.data

    res1 = client.post(
        f"/events/{event_id}/feedback",
        data={
            "rating": "4",
            "comment": "Great mentors and labs."
        },
        follow_redirects=True,
    )

    assert res1.status_code == 200
    assert b"4.0 / 5.0" in res1.data
    assert b"Great mentors and labs." in res1.data

    res2 = client.post(
        f"/events/{event_id}/feedback",
        data={
            "rating": "5",
            "comment": "Best event of the semester!"
        },
        follow_redirects=True,
    )

    assert res2.status_code == 200
    assert b"5.0 / 5.0" in res2.data
    assert b"Best event of the semester!" in res2.data

    with app.app_context():
        entries = EventFeedback.query.filter_by(
            eventID=event_id,
            userID=seed_users["student_id"]
        ).all()

        assert len(entries) == 1
        assert entries[0].rating == 5


def test_feedback_rating_check_constraint(app, seed_users):
    """FR-20: Database rejects ratings outside 1 to 5."""

    event_id = _create_event_with_reg(
        app,
        seed_users["club_id"],
        seed_users["student_id"],
        status="Present"
    )

    with app.app_context():
        bad_fb = EventFeedback(
            eventID=event_id,
            userID=seed_users["student_id"],
            rating=6,
            comment="Invalid DB rating",
        )

        db.session.add(bad_fb)

        with pytest.raises(IntegrityError):
            db.session.commit()

        db.session.rollback()
