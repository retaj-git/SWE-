from extensions import db
from models.user_club import User
from models.membership import ClubMembership, ClubAnnouncement
from models.notification import Notification


def login(client, email, password="123456"):
    return client.post(
        "/login",
        data={"university_email": email, "password": password},
        follow_redirects=False,
    )


def test_faq_public_access_and_login_link(client):
    login_page = client.get("/login")
    assert login_page.status_code == 200
    assert b"View Help & FAQ" in login_page.data
    assert b"/faq" in login_page.data

    faq_res = client.get("/faq")
    assert faq_res.status_code == 200
    assert b"How to cancel ticket" in faq_res.data
    assert b"faqSearchInput" in faq_res.data
    assert b"js/faq.js" in faq_res.data


def test_dashboard_notifications_announcements_and_idor(app, client, seed_users):
    with app.app_context():
        m, _ = ClubMembership.apply(seed_users["student_id"], seed_users["club_id"])
        m.review("Approved")
        ClubAnnouncement.create_announcement(
            seed_users["club_id"], "Member Kickoff", "Join us on Sunday."
        )
        n = Notification.create_notification(
            seed_users["student_id"],
            "Welcome Notification",
            "Your dashboard is live.",
            notif_type="General",
        )
        notif_id = n.notificationID

    login(client, "student@zewailcity.edu.eg")
    dash = client.get("/dashboard")
    assert dash.status_code == 200
    assert b"Welcome Notification" in dash.data
    assert b"Member Kickoff" in dash.data
    assert b"1 Unread" in dash.data

    # Another user cannot mark this notification as read
    client.get("/logout")
    login(client, "leader@zewailcity.edu.eg")
    assert client.post(f"/notifications/{notif_id}/read").status_code == 403

    # Owner marks notification read
    client.get("/logout")
    login(client, "student@zewailcity.edu.eg")
    read_res = client.post(f"/notifications/{notif_id}/read", follow_redirects=True)
    assert read_res.status_code == 200
    with app.app_context():
        assert Notification.findByID(notif_id).isRead is True