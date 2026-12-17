from models.user_club import User, StudentClub
from models.membership import ClubMembership, ClubAnnouncement
from extensions import db


def login(client, email, password="123456"):
    return client.post(
        "/login",
        data={"university_email": email, "password": password},
        follow_redirects=False,
    )


def test_club_creation_and_admin_approval_elevates_role(app, client, seed_users):
    login(client, "student@zewailcity.edu.eg")
    res = client.post(
        "/clubs/apply",
        data={
            "club_name": "Robotics Club",
            "category": "Tech",
            "faculty_advisor": "Dr. Advisor",
            "description": "Autonomous robots and embedded systems.",
        },
        follow_redirects=True,
    )
    assert res.status_code == 200

    with app.app_context():
        club = StudentClub.findByName("Robotics Club")
        assert club is not None
        assert club.approvalStatus == "Pending"
        assert "Faculty Advisor: Dr. Advisor" in club.description
        student = User.findByID(seed_users["student_id"])
        student.isFirstLogin = False
        db.session.commit()
        club_id = club.clubID

    client.get("/logout")
    login(client, "admin@zewailcity.edu.eg")
    approve_res = client.post(
        f"/admin/clubs/{club_id}/decision",
        data={"decision": "Approved"},
        follow_redirects=True,
    )
    assert approve_res.status_code == 200

    with app.app_context():
        club = StudentClub.findByID(club_id)
        student = User.findByID(seed_users["student_id"])
        assert club.approvalStatus == "Approved"
        assert student.role == "ClubLeader"
        assert student.isFirstLogin is True


def test_membership_application_approval_and_exclusive_announcements(app, client, seed_users):
    club_id = seed_users["club_id"]

    login(client, "leader@zewailcity.edu.eg")
    ann_res = client.post(
        "/club/announcements",
        data={"club_id": club_id, "title": "Secret Workshop", "content": "Bring your laptop to Hall B."},
        follow_redirects=True,
    )
    assert ann_res.status_code == 200

    client.get("/logout")
    login(client, "student@zewailcity.edu.eg")
    before = client.get(f"/clubs/{club_id}")
    assert before.status_code == 200
    assert b"Secret Workshop" not in before.data
    assert b"Members Only" in before.data

    join_res = client.post(f"/clubs/{club_id}/join", follow_redirects=True)
    assert join_res.status_code == 200
    assert b"Application Pending" in join_res.data

    with app.app_context():
        membership = ClubMembership.get_for_user_and_club(seed_users["student_id"], club_id)
        assert membership is not None
        assert membership.status == "Pending"
        membership_id = membership.membershipID

    client.get("/logout")
    login(client, "leader@zewailcity.edu.eg")
    accept_res = client.post(
        f"/club/memberships/{membership_id}/decision",
        data={"decision": "Approved"},
        follow_redirects=True,
    )
    assert accept_res.status_code == 200

    client.get("/logout")
    login(client, "student@zewailcity.edu.eg")
    after = client.get(f"/clubs/{club_id}")
    assert after.status_code == 200
    assert b"Secret Workshop" in after.data
    assert b"Active Member" in after.data

    with app.app_context():
        student = User.findByID(seed_users["student_id"])
        assert any(c.clubID == club_id for c in student.affiliated_clubs)


def test_membership_and_announcement_idor_protection(app, client, seed_users):
    with app.app_context():
        other_leader = User(
            fullName="Other Leader",
            universityEmail="otherleader@zewailcity.edu.eg",
            role="ClubLeader",
            isFirstLogin=False,
        )
        other_leader.set_password("123456")
        db.session.add(other_leader)
        db.session.commit()

        membership, _ = ClubMembership.apply(seed_users["student_id"], seed_users["club_id"])
        announcement = ClubAnnouncement.create_announcement(
            seed_users["club_id"], "Internal Note", "Owner only."
        )
        m_id = membership.membershipID
        a_id = announcement.announcementID

    login(client, "otherleader@zewailcity.edu.eg")
    assert client.post(f"/club/memberships/{m_id}/decision", data={"decision": "Approved"}).status_code == 403
    assert client.post(
        "/club/announcements",
        data={"club_id": seed_users["club_id"], "title": "Hijack", "content": "No access"},
    ).status_code == 403
    assert client.post(f"/club/announcements/{a_id}/delete").status_code == 403


def test_club_leader_onboarding_modal_and_dismissal(app, client, seed_users):
    login(client, "leader@zewailcity.edu.eg")
    first_visit = client.get("/club/portal")
    assert first_visit.status_code == 200
    assert b"clubLeaderOnboardingModal" in first_visit.data

    dismiss = client.post("/club/onboarding/complete")
    assert dismiss.status_code == 200
    assert dismiss.get_json() == {"status": "ok", "isFirstLogin": False}

    with app.app_context():
        leader = User.findByID(seed_users["leader_id"])
        assert leader.isFirstLogin is False

    second_visit = client.get("/club/portal")
    assert second_visit.status_code == 200
    assert b"clubLeaderOnboardingModal" not in second_visit.data