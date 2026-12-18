
import os
import tempfile
import threading
from datetime import date, timedelta

from app import create_app
from extensions import db
from models.user_club import User, StudentClub
from models.event import Event
from models.registration_ticket import EventRegistration


def test_concurrent_registration_no_overbooking_nfr04():
    """
    NFR-04 Reliability Test:
    10 students attempt to register simultaneously for an event
    with only one available seat.
    Exactly 1 student should be registered and 9 waitlisted.
    """

    fd, db_path = tempfile.mkstemp(suffix=".sqlite3")
    os.close(fd)

    try:
        test_app = create_app({
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{db_path}",
            "SQLALCHEMY_ENGINE_OPTIONS": {
                "connect_args": {
                    "check_same_thread": False,
                    "timeout": 30
                }
            },
            "MAIL_SUPPRESS_SEND": True,
            "WTF_CSRF_ENABLED": False,
        })

        student_ids = []

        with test_app.app_context():
            db.create_all()

            leader = User(
                fullName="Concurrency Leader",
                universityEmail="cleader@zewailcity.edu.eg",
                role="ClubLeader",
            )
            leader.set_password("123456")
            db.session.add(leader)
            db.session.flush()

            club = StudentClub(
                leaderID=leader.userID,
                clubName="Concurrency Club",
                description="Stress test club.",
                category="Tech",
                approvalStatus="Approved",
            )
            db.session.add(club)
            db.session.flush()

            event = Event(
                clubID=club.clubID,
                title="Single Seat Seminar",
                description="NFR-04 concurrency test event.",
                category="Workshop",
                eventDate=date.today() + timedelta(days=7),
                timeSlot="12:00 - 13:00",
                venueLocation="Room 101",
                maxCapacity=1,
                availableSeats=1,
                status="Published",
            )
            db.session.add(event)

            for i in range(10):
                student = User(
                    fullName=f"Concurrent Student {i}",
                    universityEmail=f"cstudent{i}@zewailcity.edu.eg",
                    role="Student",
                )
                student.set_password("123456")
                db.session.add(student)
                db.session.flush()

                student_ids.append(student.userID)

            db.session.commit()
            event_id = event.eventID

        barrier = threading.Barrier(10)
        errors = []
        results = []
        lock = threading.Lock()

        def worker(user_id):
            try:
                client = test_app.test_client()

                with client.session_transaction() as sess:
                    sess["user_id"] = user_id
                    sess["role"] = "Student"

                barrier.wait(timeout=10)

                response = client.post(
                    f"/events/{event_id}/register",
                    follow_redirects=False,
                )

                with lock:
                    results.append(response.status_code)

            except Exception as exc:
                with lock:
                    errors.append(exc)

        threads = [
            threading.Thread(target=worker, args=(user_id,))
            for user_id in student_ids
        ]

        for thread in threads:
            thread.start()

        for thread in threads:
            thread.join(timeout=30)

        assert all(not thread.is_alive() for thread in threads), \
            "Some worker threads did not finish."

        assert not errors, f"Worker thread errors: {errors}"

        assert len(results) == 10, \
            f"Expected 10 responses, got {len(results)}"

        assert all(status < 500 for status in results), \
            f"Server error occurred: {results}"

        with test_app.app_context():
            confirmed = EventRegistration.query.filter_by(
                eventID=event_id,
                attendanceStatus="Registered"
            ).all()

            waitlisted = EventRegistration.query.filter_by(
                eventID=event_id,
                attendanceStatus="Waitlisted"
            ).all()

            ev = db.session.get(Event, event_id)

            assert len(confirmed) == 1
            assert len(waitlisted) == 9
            assert ev.availableSeats == 0

            assert confirmed[0].ticket is not None

            assert sorted(
                w.waitlistPosition for w in waitlisted
            ) == list(range(1, 10))

            db.session.remove()
            db.drop_all()

    finally:
        if os.path.exists(db_path):
            os.remove(db_path)
