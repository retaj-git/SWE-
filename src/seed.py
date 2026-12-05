from app import create_app
from extensions import db
from models.user_club import User, StudentClub

app = create_app()

with app.app_context():
    if not User.findByEmail("admin@zewailcity.edu.eg"):
        admin = User(fullName="Student Affairs Admin", universityEmail="admin@zewailcity.edu.eg", role="SystemAdmin")
        admin.set_password("123456")

        leader = User(fullName="IEEE Club President", universityEmail="leader@zewailcity.edu.eg", role="ClubLeader", contactPhone="01000000001")
        leader.set_password("123456")

        student = User(fullName="Nada Mohammed Kulaib", universityEmail="s-nada.kulaib@zewailcity.edu.eg", role="Student", contactPhone="01000000002")
        student.set_password("123456")

        db.session.add_all([admin, leader, student])
        db.session.commit()

        ieee_club = StudentClub(
            leaderID=leader.userID,
            clubName="IEEE Zewail City Student Branch",
            description="Technical workshops, hackathons, and engineering competitions.",
            category="Tech",
            approvalStatus="Approved",
        )
        db.session.add(ieee_club)
        db.session.commit()
        print("Seed data inserted successfully!")
    else:
        print("Seed data already exists.")