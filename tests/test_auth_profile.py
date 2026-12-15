from models.user_club import User

def login(client, email, password="123456"):
    return client.post("/login", data={"university_email": email, "password": password}, follow_redirects=False)

def test_password_hashing_and_login(app, client, seed_users):
    with app.app_context():
        user = User.findByEmail("student@zewailcity.edu.eg")
        assert user is not None
        assert user.hashedPassword != "123456"
        assert user.verifyPassword("123456") is True
    res = login(client, "student@zewailcity.edu.eg")
    assert res.status_code == 302

def test_rbac_blocks_student_from_admin_routes(client, seed_users):
    login(client, "student@zewailcity.edu.eg")
    res = client.get("/admin/clubs")
    assert res.status_code == 403
