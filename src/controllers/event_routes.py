from flask import Blueprint, render_template
event_bp = Blueprint("events", __name__)

@event_bp.route("/")
def index():
    return render_template("base.html")