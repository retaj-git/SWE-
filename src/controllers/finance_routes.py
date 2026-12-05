from flask import Blueprint, render_template, request, redirect, url_for, session, flash
from extensions import db
from controllers.auth_routes import verify_role_access

finance_bp = Blueprint("finance", __name__)

# TODO (Salsabel - FR-13, FR-14, FR-15):
# - GET/POST /admin/finance (SystemAdmin) -> finance/audit_expenses.html
# - GET/POST /club/budget (ClubLeader) -> finance/club_budget.html
