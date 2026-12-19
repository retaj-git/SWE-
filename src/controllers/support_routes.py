from flask import Blueprint, render_template, request
from models.faq import FAQ

support_bp = Blueprint("support", __name__)


@support_bp.route("/faq")
def faq_page():
    """FR-18: Public interactive Help & FAQ page with instant client-side search."""
    FAQ.seed_defaults_if_empty()
    faqs = FAQ.get_all_ordered()
    categories = FAQ.get_categories()
    initial_query = request.args.get("q", "").strip()
    return render_template(
        "support/faq.html",
        faqs=faqs,
        categories=categories,
        initial_query=initial_query,
    )


@support_bp.app_errorhandler(404)
def not_found_error(error):
    return render_template("errors/404.html"), 404


@support_bp.app_errorhandler(500)
def internal_error(error):
    return render_template("errors/500.html"), 500