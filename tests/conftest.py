import pytest
from app import create_app
from extensions import db
from models.user_club import User, StudentClub

@pytest.fixture
def app():
    test_app = create_app({
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        "MAIL_SUPPRESS_SEND": True,
        "WTF_CSRF_ENABLED": False,
    })
    with test_app.app_context():
        db.create_all()
        yield test_app
        db.session.remove()
        db.drop_all()

@pytest.fixture
def client(app):
    return app.test_client()

@pytest.fixture
def seed_users(app):
    with app.app_context():
        admin = User(fullName="System Admin", universityEmail="admin@zewailcity.edu.eg", role="SystemAdmin")
        admin.set_password("123456")
        leader = User(fullName="Club Leader", universityEmail="leader@zewailcity.edu.eg", role="ClubLeader", isFirstLogin=True)
        leader.set_password("123456")
        student = User(fullName="Test Student", universityEmail="student@zewailcity.edu.eg", role="Student", contactPhone="01012345678")
        student.set_password("123456")
        db.session.add_all([admin, leader, student])
        db.session.commit()

        club = StudentClub(leaderID=leader.userID, clubName="IEEE Zewail City", description="Engineering club.", category="Tech", approvalStatus="Approved")
        db.session.add(club)
        db.session.commit()
        return {"admin_id": admin.userID, "leader_id": leader.userID, "student_id": student.userID, "club_id": club.clubID}
