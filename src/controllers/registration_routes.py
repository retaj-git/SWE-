from flask import Blueprint, render_template, request, redirect, url_for, session, flash
from extensions import db
from controllers.auth_routes import verify_role_access

registration_bp = Blueprint("registration", __name__)

# TODO (Shrouk - FR-06, FR-07):
# - POST /events/<int:event_id>/register (Student) -> تسجيل بـ Transaction Lock + توليد QR Code
# - GET /my-tickets (Student) -> tickets/my_tickets.html
