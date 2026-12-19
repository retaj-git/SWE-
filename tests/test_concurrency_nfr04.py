import threading
from datetime import date, timedelta
from app import create_app
from extensions import db
from models.user_club import User, StudentClub
from models.event import Event
from models.registration_ticket import EventRegistration, DigitalTicket
from models.notification import Notification


def test_concurrent_registration_prevents_overbooking_nfr04(tmp_path):
    """NFR-04: 10 concurrent threads compete for 1 seat -> exactly 1 registered, 9 waitlisted, 0 overbooking."""
    db_file = tmp_path / "nfr04_concurrency.db"
    test_app = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{db_file}",
            "SQLALCHEMY_ENGINE_OPTIONS": {
                "connect_args": {"timeout": 30, "check_same_thread": False}
            },
            "MAIL_SUPPRESS_SEND": True,
            "WTF_CSRF_ENABLED": False,
        }
    )

    student_emails = []
    with test_app.app_context():
        leader = User(
            fullName="Concurrency Leader",
            universityEmail="cleader@zewailcity.edu.eg",
            role="ClubLeader",
            isFirstLogin=False,
        )
        leader.set_password("123456")
        db.session.add(leader)
        db.session.flush()

        club = StudentClub(
            leaderID=leader.userID,
            clubName="Concurrency Club",
            description="Stress test host club",
            category="Tech",
            approvalStatus="Approved",
        )
        db.session.add(club)
        db.session.flush()

        ev = Event(
            clubID=club.clubID,
            title="Exclusive 1-Seat Masterclass",
            description="Only one seat available",
            category="Workshop",
            eventDate=date.today() + timedelta(days=5),
            timeSlot="10:00 - 12:00",
            venueLocation="Room 105",
            maxCapacity=1,
            availableSeats=1,
            status="Published",
        )
        db.session.add(ev)

        for i in range(1, 11):
            email = f"concurrent_student_{i}@zewailcity.edu.eg"
            student = User(
                fullName=f"Concurrent Student {i}",
                universityEmail=email,
                role="Student",
            )
            student.set_password("123456")
            db.session.add(student)
            student_emails.append(email)

        db.session.commit()
        event_id = ev.eventID

    # Pre-authenticate 10 independent test clients so all 10 threads race purely on /register
    clients = []
    for email in student_emails:
        c = test_app.test_client()
        login_res = c.post(
            "/login",
            data={"university_email": email, "password": "123456"},
            follow_redirects=False,
        )
        assert login_res.status_code == 302
        clients.append(c)

    barrier = threading.Barrier(10)
    errors = []
    statuses = []
    lock = threading.Lock()

    def worker(test_client):
        try:
            barrier.wait(timeout=10)
            resp = test_client.post(f"/events/{event_id}/register", follow_redirects=True)
            with lock:
                statuses.append(resp.status_code)
        except Exception as exc:
            with lock:
                errors.append(exc)

    threads = [threading.Thread(target=worker, args=(c,)) for c in clients]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=20)

    assert not errors, f"Concurrency worker errors: {errors}"
    assert len(statuses) == 10 and all(code == 200 for code in statuses)

    with test_app.app_context():
        event = Event.findByID(event_id)
        registered = EventRegistration.query.filter_by(
            eventID=event_id, attendanceStatus="Registered"
        ).all()
        waitlisted = EventRegistration.query.filter_by(
            eventID=event_id, attendanceStatus="Waitlisted"
        ).all()
        tickets = DigitalTicket.query.all()
        waitlist_notifs = Notification.query.filter_by(notifType="Waitlist").all()

        assert event.availableSeats == 0
        assert len(registered) == 1
        assert len(tickets) == 1
        assert len(waitlisted) == 9
        assert sorted(w.waitlistPosition for w in waitlisted) == list(range(1, 10))
        assert len(waitlist_notifs) == 9