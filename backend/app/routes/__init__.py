"""API route blueprints."""

from flask import Blueprint

from app.routes.auth import auth
from app.routes.business_profiles import business_profiles
from app.routes.customers import customers
from app.routes.expenses import expenses
from app.routes.health import health
from app.routes.products import products
from app.routes.reports import reports
from app.routes.sales import sales
from app.routes.assistant import assistant
from app.routes.suppliers import suppliers
from app.routes.purchases import purchases
from app.routes.memberships import memberships
from app.routes.recurring_expenses import recurring_expenses
from app.routes.audit import stage4_audit

api = Blueprint("api", __name__)
api.register_blueprint(health)
api.register_blueprint(auth, url_prefix="/auth")
api.register_blueprint(business_profiles, url_prefix="/businesses")
api.register_blueprint(customers, url_prefix="/businesses")
api.register_blueprint(products, url_prefix="/businesses")
api.register_blueprint(sales, url_prefix="/businesses")
api.register_blueprint(expenses, url_prefix="/businesses")
api.register_blueprint(reports, url_prefix="/businesses")
api.register_blueprint(assistant, url_prefix="/businesses")
api.register_blueprint(suppliers, url_prefix="/businesses")
api.register_blueprint(purchases, url_prefix="/businesses")
api.register_blueprint(memberships, url_prefix="/businesses")
api.register_blueprint(recurring_expenses, url_prefix="/businesses")
api.register_blueprint(stage4_audit, url_prefix="/businesses")
