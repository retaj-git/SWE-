from models.user_club import User


def login(client, email, password="123456"):
    return client.post(
        "/login",
        data={"university_email": email, "password": password},
        follow_redirects=False,
    )


def test_password_hashing_and_role_redirects(app, client, seed_users):
    with app.app_context():
        user = User.findByEmail("student@zewailcity.edu.eg")
        assert user is not None
        assert user.hashedPassword != "123456"
        assert user.verifyPassword("123456") is True
        assert user.verifyPassword("wrong-pass") is False

    res_student = login(client, "student@zewailcity.edu.eg")
    assert res_student.status_code == 302
    assert "/dashboard" in res_student.headers["Location"]

    client.get("/logout")
    res_leader = login(client, "leader@zewailcity.edu.eg")
    assert res_leader.status_code == 302
    assert "/club/portal" in res_leader.headers["Location"]

    client.get("/logout")
    res_admin = login(client, "admin@zewailcity.edu.eg")
    assert res_admin.status_code == 302
    assert "/admin/clubs" in res_admin.headers["Location"]


def test_registration_and_duplicate_email_prevention(app, client, seed_users):
    res = client.post(
        "/register",
        data={
            "full_name": "New Student",
            "university_email": "newstudent@zewailcity.edu.eg",
            "password": "StrongPassword1!",
            "contact_phone": "01099887766",
        },
        follow_redirects=True,
    )
    assert res.status_code == 200
    with app.app_context():
        created = User.findByEmail("newstudent@zewailcity.edu.eg")
        assert created is not None
        assert created.role == "Student"
        assert created.hashedPassword != "StrongPassword1!"

    dup_res = client.post(
        "/register",
        data={
            "full_name": "Duplicate User",
            "university_email": "newstudent@zewailcity.edu.eg",
            "password": "StrongPassword1!",
        },
        follow_redirects=True,
    )
    assert b"already registered" in dup_res.data


def test_profile_update_validation(app, client, seed_users):
    login(client, "student@zewailcity.edu.eg")

    bad_res = client.post(
        "/profile",
        data={"full_name": "Test Student", "contact_phone": "abc-123", "bio": "CSAI"},
        follow_redirects=True,
    )
    assert b"Invalid phone number format" in bad_res.data

    ok_res = client.post(
        "/profile",
        data={"full_name": "Updated Student", "contact_phone": "01122334455", "bio": "AI enthusiast"},
        follow_redirects=True,
    )
    assert b"Profile updated successfully!" in ok_res.data
    with app.app_context():
        user = User.findByEmail("student@zewailcity.edu.eg")
        assert user.fullName == "Updated Student"
        assert user.contactPhone == "01122334455"
        assert user.bio == "AI enthusiast"


def test_rbac_blocks_unauthorized_roles(client, seed_users):
    login(client, "student@zewailcity.edu.eg")
    assert client.get("/admin/clubs").status_code == 403
    assert client.get("/club/portal").status_code == 403
    assert client.get("/club/memberships").status_code == 403
    assert client.post("/club/onboarding/complete").status_code == 403

    client.get("/logout")
    login(client, "leader@zewailcity.edu.eg")
    assert client.get("/admin/clubs").status_code == 403