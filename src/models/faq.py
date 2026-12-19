from extensions import db


DEFAULT_FAQS = [
    {
        "category": "Account & Login",
        "question": "How do I create an account or log in?",
        "answer": (
            "Click 'Create an account' on the Login page and register using your Zewail City "
            "university email. After registering, sign in on the Login page; students are directed "
            "to their dashboard, Club Leaders to the Club Portal, and Admins to the approvals queue."
        ),
        "displayOrder": 1,
    },
    {
        "category": "Account & Login",
        "question": "How do I update my profile picture, phone number, or bio?",
        "answer": (
            "Open 'My Profile' from the navigation bar. You can upload a PNG, JPG, JPEG, or WEBP "
            "avatar (max 5MB), update your Egyptian mobile or international phone number, and write "
            "a short bio (up to 500 characters)."
        ),
        "displayOrder": 2,
    },
    {
        "category": "Events & Tickets",
        "question": "How do I register for a campus event and get my QR ticket?",
        "answer": (
            "Browse upcoming activities in the Events Feed, open any published event, and click "
            "'Register Now'. When seats are available, your registration is confirmed immediately, "
            "a unique digital QR ticket is added to 'My Tickets', and a confirmation notification "
            "and email are sent to you."
        ),
        "displayOrder": 1,
    },
    {
        "category": "Events & Tickets",
        "question": "How to cancel ticket or withdraw my event registration?",
        "answer": (
            "Go to 'My Tickets' from the top menu, find the event you want to leave, and click "
            "'Cancel Registration'. Your QR ticket will be revoked immediately, and if another "
            "student is waiting on the waitlist, the first student in line (FIFO) is automatically "
            "promoted and receives a new ticket. Note: You cannot cancel after checking in."
        ),
        "displayOrder": 2,
    },
    {
        "category": "Events & Tickets",
        "question": "What happens when an event is full (Waitlist)?",
        "answer": (
            "If an event reaches maximum capacity, you can click 'Event Full - Join Waitlist'. "
            "You are assigned a FIFO waitlist position. Whenever a registered attendee cancels, "
            "the next waitlisted student is automatically promoted, issued a QR ticket, and "
            "notified via both the dashboard and email."
        ),
        "displayOrder": 3,
    },
    {
        "category": "Events & Tickets",
        "question": "What happens if an organizer cancels an event?",
        "answer": (
            "If a Club Leader or System Admin cancels an event, its status changes to 'Cancelled' "
            "with the cancellation reason displayed on the event page. All issued tickets are "
            "invalidated, and every registered or waitlisted student receives an in-app notification "
            "and email explaining the cancellation."
        ),
        "displayOrder": 4,
    },
    {
        "category": "Clubs & Memberships",
        "question": "How do I join a student club and view member-only announcements?",
        "answer": (
            "Open the 'Clubs' directory, pick an approved club, and click 'Join Club'. Your request "
            "stays Pending until the Club Leader accepts or rejects it. Once approved, you appear "
            "as an Active Member and unlock that club's exclusive member-only announcements."
        ),
        "displayOrder": 1,
    },
    {
        "category": "Clubs & Memberships",
        "question": "How can I start a new student club?",
        "answer": (
            "From your Profile or the Clubs directory, click '+ Request New Club' and submit the "
            "proposed club name, category, mission description, and optional faculty advisor details. "
            "Once Student Affairs approves it, your account is elevated to Club Leader."
        ),
        "displayOrder": 2,
    },
    {
        "category": "Club Leaders",
        "question": "How do Club Leaders check in attendees at the venue?",
        "answer": (
            "Club Leaders can open the QR Scanner from their portal to scan students' digital QR "
            "tickets at the entrance. Valid unused tickets are marked Present automatically; "
            "duplicate or invalid tickets are rejected."
        ),
        "displayOrder": 1,
    },
    {
        "category": "Club Leaders",
        "question": "How do Club Leaders manage club budgets and expenses?",
        "answer": (
            "Use the Club Budget section to submit expense requests with receipts, track remaining "
            "semester allocations, and view audited category spending reports once reviewed by "
            "Student Affairs."
        ),
        "displayOrder": 2,
    },
]


class FAQ(db.Model):
    """Interactive Help & FAQ item (FR-18)."""
    __tablename__ = "faqs"

    faqID = db.Column(db.Integer, primary_key=True, autoincrement=True)
    category = db.Column(db.String(50), nullable=False, index=True)
    question = db.Column(db.String(255), nullable=False)
    answer = db.Column(db.Text, nullable=False)
    displayOrder = db.Column(db.Integer, nullable=False, default=0)

    @classmethod
    def get_all_ordered(cls):
        return cls.query.order_by(cls.category.asc(), cls.displayOrder.asc(), cls.faqID.asc()).all()

    @classmethod
    def get_categories(cls):
        rows = db.session.query(cls.category).distinct().order_by(cls.category.asc()).all()
        return [r[0] for r in rows]

    @classmethod
    def seed_defaults_if_empty(cls) -> None:
        if cls.query.first() is not None:
            return
        for item in DEFAULT_FAQS:
            db.session.add(cls(**item))
        db.session.commit()

    def __repr__(self) -> str:
        return f"<FAQ {self.faqID}: {self.question[:40]!r}>"