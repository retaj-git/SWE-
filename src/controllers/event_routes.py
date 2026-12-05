from flask import Blueprint, render_template, request, redirect, url_for, session, flash
from extensions import db
from controllers.auth_routes import verify_role_access

event_bp = Blueprint("events", __name__)

# TODO (Retaj - FR-04, FR-05, FR-17):
# - GET/POST /events/create (ClubLeader) -> create_event.html
# - GET /events -> events_feed.html (عرض + بحث + فلترة)
# - GET /events/<int:event_id> -> event_details.html
# - GET /dashboard (Student) -> dashboard.html
