from datetime import date
import bcrypt
from extensions import db


class User(db.Model):
    __tablename__ = "users"

    userID = db.Column(db.Integer, primary_key=True, autoincrement=True)
    fullName = db.Column(db.String(100), nullable=False)
    universityEmail = db.Column(db.String(120), unique=True, nullable=False)
    hashedPassword = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(30), nullable=False, default="Student")
    contactPhone = db.Column(db.String(20), nullable=True)
    bio = db.Column(db.Text, nullable=True)
    profilePicture = db.Column(db.String(255), nullable=True)
    isFirstLogin = db.Column(db.Boolean, default=True, nullable=False)

    clubs = db.relationship("StudentClub", backref="leader", lazy=True)

    @property
    def affiliated_clubs(self):
        """Return approved StudentClub objects derived from ClubMembership (FR-12)."""
        records = getattr(self, "memberships", [])
        return [m.club for m in records if m.status == "Approved" and m.club is not None]

    def set_password(self, plain_password: str) -> None:
        salt = bcrypt.gensalt()
        self.hashedPassword = bcrypt.hashpw(
            plain_password.encode("utf-8"), salt
        ).decode("utf-8")

    def verifyPassword(self, plain_password: str) -> bool:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"),
            self.hashedPassword.encode("utf-8"),
        )

    def updateProfile(
        self,
        full_name: str,
        contact_phone: str,
        bio: str = None,
        profile_picture: str = None,
    ) -> None:
        self.fullName = full_name.strip()
        self.contactPhone = contact_phone.strip() if contact_phone else None
        self.bio = bio.strip() if bio else None
        if profile_picture is not None:
            self.profilePicture = profile_picture
        db.session.commit()

    def markOnboardingComplete(self) -> None:
        """Persist dismissal of the Club Leader onboarding modal (FR-19)."""
        self.isFirstLogin = False
        db.session.commit()

    def elevateToClubLeader(self) -> None:
        """Elevate a Student to ClubLeader and trigger first-login onboarding (FR-03, FR-19)."""
        if self.role == "Student":
            self.role = "ClubLeader"
            self.isFirstLogin = True
            db.session.commit()

    @classmethod
    def findByEmail(cls, email: str):
        return cls.query.filter_by(universityEmail=email.strip().lower()).first()

    @classmethod
    def findByID(cls, user_id: int):
        return db.session.get(cls, user_id)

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
    approvalStatus = db.Column(db.String(20), nullable=False, default="Pending")

    @property
    def approved_member_count(self) -> int:
        records = getattr(self, "membership_records", [])
        return sum(1 for m in records if m.status == "Approved")

    def updateApprovalStatus(self, new_status: str) -> None:
        self.approvalStatus = new_status
        db.session.commit()

    def updateClubDetails(self, description: str, category: str) -> None:
        self.description = description.strip()
        self.category = category.strip()
        db.session.commit()

    @classmethod
    def findByID(cls, club_id: int):
        return db.session.get(cls, club_id)

    @classmethod
    def findByName(cls, club_name: str):
        return cls.query.filter_by(clubName=club_name.strip()).first()

    @classmethod
    def getApprovedClubs(cls, category: str = None, search: str = None):
        query = cls.query.filter_by(approvalStatus="Approved")
        if category and category != "All":
            query = query.filter_by(category=category)
        if search:
            term = f"%{search.strip()}%"
            query = query.filter(
                db.or_(cls.clubName.ilike(term), cls.description.ilike(term))
            )
        return query.order_by(cls.clubName.asc()).all()

    @classmethod
    def getByLeader(cls, leader_id: int):
        return cls.query.filter_by(leaderID=leader_id).order_by(cls.creationDate.desc()).all()

    @classmethod
    def getByStatus(cls, status: str):
        return cls.query.filter_by(approvalStatus=status).order_by(cls.creationDate.desc()).all()

    @classmethod
    def getAllOrdered(cls):
        return cls.query.order_by(cls.creationDate.desc()).all()

    def save(self) -> None:
        db.session.add(self)
        db.session.commit()