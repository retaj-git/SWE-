import os
from flask import Flask
from config import Config
from extensions import db

from controllers.auth_routes import auth_bp
from controllers.club_routes import club_bp
from controllers.event_routes import event_bp
from controllers.registration_routes import registration_bp
from controllers.attendance_routes import attendance_bp
from controllers.finance_routes import finance_bp

def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    db.init_app(app)

    # Register MVC Blueprints
    app.register_blueprint(auth_bp)
    app.register_blueprint(club_bp)
    app.register_blueprint(event_bp)
    app.register_blueprint(registration_bp)
    app.register_blueprint(attendance_bp)
    app.register_blueprint(finance_bp)

    with app.app_context():
        # Import models so SQLAlchemy creates all tables
        from models import user_club, event, registration_ticket, finance
        db.create_all()

    return app

app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)