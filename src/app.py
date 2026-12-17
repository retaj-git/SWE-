import os
import sys
from flask import Flask
from config import Config
from extensions import db, mail

from controllers.auth_routes import auth_bp
from controllers.club_routes import club_bp
from controllers.event_routes import event_bp
from controllers.registration_routes import registration_bp
from controllers.attendance_routes import attendance_bp
from controllers.finance_routes import finance_bp
from controllers.support_routes import support_bp

def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)

    for folder_key in ("UPLOAD_FOLDER", "PRIVATE_RECEIPT_FOLDER", "PROFILE_UPLOAD_FOLDER", "EVENT_UPLOAD_FOLDER"):
        os.makedirs(app.config[folder_key], exist_ok=True)

    db.init_app(app)
    mail.init_app(app)

    app.register_blueprint(auth_bp)
    app.register_blueprint(club_bp)
    app.register_blueprint(event_bp)
    app.register_blueprint(registration_bp)
    app.register_blueprint(attendance_bp)
    app.register_blueprint(finance_bp)
    app.register_blueprint(support_bp)

    with app.app_context():
        from models import user_club, event, registration_ticket, finance, membership, feedback, faq, notification
        db.create_all()

    return app

if "pytest" not in sys.modules:
    app = create_app()

if __name__ == "__main__":
    host = os.getenv("FLASK_HOST", "0.0.0.0")
    port = int(os.getenv("FLASK_PORT", 5000))
    debug = os.getenv("FLASK_DEBUG", "False").lower() == "true"
    app.run(host=host, port=port, debug=debug)
