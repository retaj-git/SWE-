import io
import os
from datetime import date, timedelta
from decimal import Decimal
from extensions import db
from models.user_club import User, StudentClub
from models.finance import ClubBudget, ExpenseRequest
from models.event import Event
from models.registration_ticket import EventRegistration
from models.feedback import EventFeedback
from models.notification import Notification


def login(client, email, password="123456"):
    return client.post(
        "/login",
        data={"university_email": email, "password": password},
        follow_redirects=False,
    )


def _configure_private_dirs(app, tmp_path):
    private_dir = tmp_path / "private_receipts"
    public_dir = tmp_path / "public_receipts"
    private_dir.mkdir(parents=True, exist_ok=True)
    public_dir.mkdir(parents=True, exist_ok=True)
    app.config["PRIVATE_RECEIPT_FOLDER"] = str(private_dir)
    app.config["UPLOAD_FOLDER"] = str(public_dir)
    return private_dir, public_dir


def test_budget_allocation_topup_and_rbac_fr13(app, client, seed_users):
    # Student & ClubLeader cannot allocate budgets
    login(client, "student@zewailcity.edu.eg")
    assert client.get("/finance/audit").status_code == 403
    assert client.post("/finance/budgets/allocate", data={}).status_code == 403
    client.get("/logout")

    login(client, "leader@zewailcity.edu.eg")
    assert client.post("/finance/budgets/allocate", data={}).status_code == 403
    client.get("/logout")

    # Admin allocates initial Fall 2026 budget
    login(client, "admin@zewailcity.edu.eg")
    res1 = client.post(
        "/finance/budgets/allocate",
        data={
            "club_id": seed_users["club_id"],
            "academic_semester": "Fall 2026",
            "allocated_amount": "10000.00",
        },
        follow_redirects=True,
    )
    assert res1.status_code == 200
    assert b"Allocated 10000.00 EGP" in res1.data

    # Admin tops up the same semester budget
    res2 = client.post(
        "/finance/budgets/allocate",
        data={
            "club_id": seed_users["club_id"],
            "academic_semester": "Fall 2026",
            "allocated_amount": "2500.50",
        },
        follow_redirects=True,
    )
    assert res2.status_code == 200
    assert b"Added 2500.50 EGP" in res2.data

    # Invalid zero/negative amount is rejected
    bad_res = client.post(
        "/finance/budgets/allocate",
        data={
            "club_id": seed_users["club_id"],
            "academic_semester": "Fall 2026",
            "allocated_amount": "-500",
        },
        follow_redirects=True,
    )
    assert b"greater than zero" in bad_res.data

    with app.app_context():
        budget = ClubBudget.query.filter_by(
            clubID=seed_users["club_id"],
            academicSemester="Fall 2026",
        ).first()
        assert budget is not None
        assert Decimal(str(budget.allocatedAmount)) == Decimal("12500.50")
        assert Decimal(str(budget.remainingBalance)) == Decimal("12500.50")
        assert Notification.query.filter_by(
            userID=seed_users["leader_id"], notifType="Finance"
        ).count() == 2


def test_expense_submission_private_receipt_and_idor_fr14_nfr02(app, client, seed_users, tmp_path):
    private_dir, public_dir = _configure_private_dirs(app, tmp_path)

    with app.app_context():
        budget, _ = ClubBudget.allocate_or_topup(
            seed_users["club_id"], "Fall 2026", Decimal("2000.00")
        )
        budget_id = budget.budgetID

        other_leader = User(
            fullName="Other Finance Leader",
            universityEmail="other_fin_leader@zewailcity.edu.eg",
            role="ClubLeader",
            isFirstLogin=False,
        )
        other_leader.set_password("123456")
        db.session.add(other_leader)
        db.session.commit()

    # Another ClubLeader cannot submit expenses against this club's budget (IDOR -> 403)
    login(client, "other_fin_leader@zewailcity.edu.eg")
    idor_submit = client.post(
        "/finance/expenses/submit",
        data={
            "budget_id": budget_id,
            "category": "Event Catering",
            "amount": "300.00",
            "receipt_file": (io.BytesIO(b"fake-pdf"), "invoice.pdf"),
        },
        content_type="multipart/form-data",
    )
    assert idor_submit.status_code == 403
    client.get("/logout")

    # Owning ClubLeader submits valid expense with receipt
    login(client, "leader@zewailcity.edu.eg")

    # Reject disallowed file extension
    bad_ext = client.post(
        "/finance/expenses/submit",
        data={
            "budget_id": budget_id,
            "category": "Event Catering",
            "amount": "500.00",
            "receipt_file": (io.BytesIO(b"malicious"), "script.exe"),
        },
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert b"Receipt must be PNG, JPG, JPEG, WEBP, or PDF." in bad_ext.data

    # Valid submission succeeds and stores file in PRIVATE_RECEIPT_FOLDER only
    ok_res = client.post(
        "/finance/expenses/submit",
        data={
            "budget_id": budget_id,
            "category": "Event Catering",
            "amount": "1200.00",
            "receipt_file": (io.BytesIO(b"\x89PNG\r\n\x1a\nreceipt-bytes"), "catering.png"),
        },
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert ok_res.status_code == 200
    assert b"Expense request submitted with receipt!" in ok_res.data

    # Second pending expense exceeding available_to_request (2000 - 1200 = 800) is blocked
    over_res = client.post(
        "/finance/expenses/submit",
        data={
            "budget_id": budget_id,
            "category": "Equipment & Hardware",
            "amount": "900.00",
            "receipt_file": (io.BytesIO(b"img-bytes"), "hardware.jpg"),
        },
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert b"Insufficient available budget" in over_res.data

    with app.app_context():
        exp = ExpenseRequest.query.first()
        assert exp is not None
        assert exp.auditStatus == "Pending Audit"
        exp_id = exp.expenseID
        assert os.path.isfile(private_dir / exp.receiptImagePath)
        assert not os.path.exists(public_dir / exp.receiptImagePath)

    # Owning ClubLeader can inspect receipt (200)
    owner_view = client.get(f"/finance/receipts/{exp_id}")
    assert owner_view.status_code == 200
    assert b"receipt-bytes" in owner_view.data
    client.get("/logout")

    # Unauthenticated user is redirected to login (302)
    anon_view = client.get(f"/finance/receipts/{exp_id}")
    assert anon_view.status_code == 302

    # Student is forbidden (403)
    login(client, "student@zewailcity.edu.eg")
    assert client.get(f"/finance/receipts/{exp_id}").status_code == 403
    client.get("/logout")

    # Other ClubLeader is forbidden (IDOR -> 403)
    login(client, "other_fin_leader@zewailcity.edu.eg")
    assert client.get(f"/finance/receipts/{exp_id}").status_code == 403
    client.get("/logout")

    # SystemAdmin can inspect receipt (200)
    login(client, "admin@zewailcity.edu.eg")
    admin_view = client.get(f"/finance/receipts/{exp_id}")
    assert admin_view.status_code == 200
    assert b"receipt-bytes" in admin_view.data


def test_expense_audit_approve_reject_and_balance_deduction_fr15(app, client, seed_users):
    with app.app_context():
        budget, _ = ClubBudget.allocate_or_topup(
            seed_users["club_id"], "Fall 2026", Decimal("1500.00")
        )
        exp_approve = ExpenseRequest(
            budgetID=budget.budgetID,
            amount=Decimal("600.00"),
            category="Marketing & Printing",
            receiptImagePath="receipt_1.png",
            submissionDate=date.today(),
            auditStatus="Pending Audit",
        )
        exp_reject = ExpenseRequest(
            budgetID=budget.budgetID,
            amount=Decimal("400.00"),
            category="Transportation",
            receiptImagePath="receipt_2.png",
            submissionDate=date.today(),
            auditStatus="Pending Audit",
        )
        db.session.add_all([exp_approve, exp_reject])
        db.session.commit()
        budget_id = budget.budgetID
        approve_id = exp_approve.expenseID
        reject_id = exp_reject.expenseID

    login(client, "admin@zewailcity.edu.eg")

    # Approve deducts from remainingBalance
    res_app = client.post(
        f"/finance/expenses/{approve_id}/review",
        data={"action": "approve"},
        follow_redirects=True,
    )
    assert res_app.status_code == 200
    assert b"approved and deducted" in res_app.data

    # Reject leaves remainingBalance untouched
    res_rej = client.post(
        f"/finance/expenses/{reject_id}/review",
        data={"action": "reject"},
        follow_redirects=True,
    )
    assert res_rej.status_code == 200
    assert b"has been rejected" in res_rej.data

    # Re-auditing already audited expense is prevented
    res_dup = client.post(
        f"/finance/expenses/{approve_id}/review",
        data={"action": "approve"},
        follow_redirects=True,
    )
    assert b"already been audited" in res_dup.data

    with app.app_context():
        b = ClubBudget.findByID(budget_id)
        assert Decimal(str(b.remainingBalance)) == Decimal("900.00")
        assert b.spent_amount == Decimal("600.00")
        assert ExpenseRequest.findByID(approve_id).auditStatus == "Approved"
        assert ExpenseRequest.findByID(reject_id).auditStatus == "Rejected"
        finance_notifs = Notification.query.filter_by(
            userID=seed_users["leader_id"], notifType="Finance"
        ).all()
        assert len(finance_notifs) == 2


def test_financial_analytics_api_charts_and_csv_export_fr16(app, client, seed_users):
    with app.app_context():
        budget, _ = ClubBudget.allocate_or_topup(
            seed_users["club_id"], "Fall 2026", Decimal("5000.00")
        )
        e1 = ExpenseRequest(
            budgetID=budget.budgetID,
            amount=Decimal("1000.00"),
            category="Event Catering",
            receiptImagePath="r1.png",
            submissionDate=date.today(),
            auditStatus="Pending Audit",
        )
        e2 = ExpenseRequest(
            budgetID=budget.budgetID,
            amount=Decimal("500.00"),
            category="Equipment & Hardware",
            receiptImagePath="r2.png",
            submissionDate=date.today(),
            auditStatus="Pending Audit",
        )
        e3 = ExpenseRequest(
            budgetID=budget.budgetID,
            amount=Decimal("300.00"),
            category="Transportation",
            receiptImagePath="r3.png",
            submissionDate=date.today(),
            auditStatus="Pending Audit",
        )
        db.session.add_all([e1, e2, e3])
        db.session.commit()
        assert e1.approve() is True
        assert e2.approve() is True
        # e3 remains Pending Audit

        # Seed an event with verified attendance and feedback rating for engagement analytics
        ev = Event(
            clubID=seed_users["club_id"],
            title="Annual Tech Summit",
            description="Keynotes and demos",
            category="Tech",
            eventDate=date.today() - timedelta(days=1),
            timeSlot="10:00 - 12:00",
            venueLocation="Main Hall",
            maxCapacity=100,
            availableSeats=99,
            status="Completed",
        )
        db.session.add(ev)
        db.session.flush()
        reg = EventRegistration(
            userID=seed_users["student_id"],
            eventID=ev.eventID,
            attendanceStatus="Present",
            waitlistPosition=0,
        )
        db.session.add(reg)
        db.session.commit()
        EventFeedback.submit_feedback(ev.eventID, seed_users["student_id"], 5, "Excellent summit!")

    # Student blocked from analytics API & CSV export
    login(client, "student@zewailcity.edu.eg")
    assert client.get("/api/finance/analytics").status_code == 403
    assert client.get("/finance/reports/export").status_code == 403
    client.get("/logout")

    # Club Leader views budget dashboard with Chart.js hooks & fetches analytics JSON
    login(client, "leader@zewailcity.edu.eg")
    page = client.get("/finance/budget")
    assert page.status_code == 200
    assert b"categorySpendingChart" in page.data
    assert b"finance_charts.js" in page.data

    api_res = client.get("/api/finance/analytics?semester=Fall 2026")
    assert api_res.status_code == 200
    payload = api_res.get_json()
    assert payload["scope"] == "club_leader"
    assert payload["summary"]["total_allocated"] == 5000.0
    assert payload["summary"]["total_spent"] == 1500.0
    assert payload["summary"]["total_pending"] == 300.0
    assert payload["summary"]["total_remaining"] == 3500.0
    assert payload["summary"]["utilization_pct"] == 30.0
    assert len(payload["category_spending"]) == 2
    assert payload["category_spending"][0]["category"] == "Event Catering"
    assert payload["category_spending"][0]["total"] == 1000.0
    assert payload["event_analytics"]["total_events"] == 1
    assert payload["event_analytics"]["attendance_rate_pct"] == 100.0
    assert payload["event_analytics"]["average_rating"] == 5.0

    # Leader cannot query another club_id via analytics API or CSV export
    assert client.get("/api/finance/analytics?club_id=9999").status_code == 403
    assert client.get("/finance/reports/export?club_id=9999").status_code == 403

    # Leader exports CSV report
    csv_res = client.get("/finance/reports/export?semester=Fall 2026")
    assert csv_res.status_code == 200
    assert "text/csv" in csv_res.content_type
    assert b"Expense ID,Submission Date,Club Name" in csv_res.data
    assert b"Event Catering" in csv_res.data
    assert b"1000.00" in csv_res.data
    client.get("/logout")

    # SystemAdmin views audit dashboard and system-wide analytics API
    login(client, "admin@zewailcity.edu.eg")
    audit_page = client.get("/finance/audit")
    assert audit_page.status_code == 200
    assert b"expenseStatusChart" in audit_page.data
    assert b"finance_charts.js" in audit_page.data

    admin_api = client.get("/api/finance/analytics")
    assert admin_api.status_code == 200
    assert admin_api.get_json()["scope"] == "system_admin"
    assert admin_api.get_json()["status_breakdown"]["Approved"]["count"] == 2
    assert admin_api.get_json()["status_breakdown"]["Pending Audit"]["count"] == 1