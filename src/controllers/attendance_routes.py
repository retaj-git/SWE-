from flask import Blueprint, render_template, request, jsonify
from extensions import db
from controllers.auth_routes import verify_role_access

attendance_bp = Blueprint("attendance", __name__)

# TODO (Shrouk - FR-09):
# 1. GET /scanner -> عرض صفحة tickets/scanner.html (ClubLeader only)
# 2. POST /api/scan-ticket -> استقبال qr_payload والتحقق منه وتحديث الحضور (JSON response)
