from datetime import date
import bcrypt
from extensions import db


class User(db.Model):
    __tablename__ = "users"

    userID = db.Column(db.Integer, primary_key=True, autoincrement=True)
    fullName = db.Column(db.String(100), nullable=False)
    universityEmail = db.Column(db.String(120), unique=True, nullable=False)
    hashedPassword = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(30), nullable=False, default="Student")  # Student, ClubLeader, SystemAdmin
    contactPhone = db.Column(db.String(20), nullable=True)
    isFirstLogin = db.Column(db.Boolean, default=True)

    clubs = db.relationship("StudentClub", backref="leader", lazy=True)

    def set_password(self, plain_password: str) -> None:
        salt = bcrypt.gensalt()
        self.hashedPassword = bcrypt.hashpw(
            plain_password.encode("utf-8"), salt
        ).decode("utf-8")

    def verifyPassword(self, plain_password: str) -> bool:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"),
            self.hashedPassword.encode("utf-8")
        )

    def updateProfile(self, full_name: str, contact_phone: str) -> None:
        self.fullName = full_name.strip()
        self.contactPhone = contact_phone.strip() if contact_phone else None
        db.session.commit()

    @classmethod
    def findByEmail(cls, email: str):
        return cls.query.filter_by(universityEmail=email.strip().lower()).first()

    def save(self) -> None:
        db.session.add(self)
        db.session.commit()


class StudentClub(db.Model):
    __tablename__ = "clubs"

    clubID = db.Column(db.Integer, primary_key=True, autoincrement=True)
    leaderID = db.Column(db.Integer, db.ForeignKey("users.userID"), nullable=False)
    clubName = db.Column(db.String(100), unique=True, nullable=False)
    description = db.Column(db.Text, nullable=False)
    category = db.Column(db.String(50), nullable=False)
    creationDate = db.Column(db.Date, nullable=False, default=date.today)
    approvalStatus = db.Column(db.String(20), nullable=False, default="Pending")  # Pending, Approved, Rejected

    def updateApprovalStatus(self, new_status: str) -> None:
        self.approvalStatus = new_status
        db.session.commit()

    def updateClubDetails(self, description: str, category: str) -> None:
        self.description = description.strip()
        self.category = category.strip()
        db.session.commit()

    def save(self) -> None:
        db.session.add(self)
        db.session.commit()