import os
from flask import Blueprint, render_template, current_app

support_bp = Blueprint("support", __name__)

@support_bp.route("/faq")
def faq_page():
    template_path = os.path.join(current_app.root_path, "templates", "support", "faq.html")
    if os.path.exists(template_path) and os.path.getsize(template_path) > 0:
        return render_template("support/faq.html")
    return "<h3>FAQ Module Coming Soon</h3>", 200

@support_bp.app_errorhandler(404)
def not_found_error(error):
    return render_template("errors/404.html"), 404

@support_bp.app_errorhandler(500)
def internal_error(error):
    return render_template("errors/500.html"), 500
