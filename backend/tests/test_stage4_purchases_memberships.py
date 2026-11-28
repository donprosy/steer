from urllib.parse import parse_qs, urlparse

from app import db
from app.models import (
    Business,
    BusinessInvitation,
    BusinessMembership,
    Expense,
    Product,
    Supplier,
    SupplierPurchasePayment,
    User,
)
from app.services.auth_service import create_session, utc_now


def create_role_session(app, client, role="owner"):
    with app.app_context():
        user = User(
            email=f"stage4-{role}-{id(client)}@example.test",
            display_name="Stage 4 Tester",
            password_hash="unused",
            email_verified_at=utc_now(),
        )
        business = Business(name="Stage 4 Business")
        membership = BusinessMembership(
            business=business, user=user, role=role, status="active"
        )
        db.session.add_all([user, business, membership])
        db.session.flush()
        _, raw_session = create_session(user)
        business_id = business.id
        db.session.commit()
    client.set_cookie("dpbm_auth", raw_session)
    return business_id


def create_invited_user_session(app, client, email):
    with app.app_context():
        user = User(
            email=email,
            display_name="Invited Member",
            password_hash="unused",
            email_verified_at=utc_now(),
        )
        db.session.add(user)
        db.session.flush()
        _, raw_session = create_session(user)
        db.session.commit()
    client.set_cookie("dpbm_auth", raw_session)


def test_supplier_purchase_receive_pay_cancel_is_transactional(app, client, csrf_headers):
    business_id = create_role_session(app, client)
    with app.app_context():
        supplier = Supplier(business_id=business_id, full_name="Purchase Supplier")
        product = Product(
            business_id=business_id,
            name="Rice",
            category="Food",
            type="product",
            sku="RICE",
            selling_price="6000",
            purchase_cost="4000",
            quantity_on_hand="10",
        )
        db.session.add_all([supplier, product])
        db.session.commit()
        supplier_id = supplier.id
        product_id = product.id

    base = f"/api/v1/businesses/{business_id}/supplier-purchases"
    created = client.post(
        base,
        headers=csrf_headers,
        json={
            "supplier_id": supplier_id,
            "reference_number": "PURCHASE-TEST-1",
            "purchase_date": "2026-11-28",
            "initial_payment_amount": "1000.00",
            "items": [{"product_id": product_id, "quantity": "5", "unit_cost": "4000"}],
        },
    )
    assert created.status_code == 201, created.get_json()
    purchase = created.get_json()["purchase"]
    assert purchase["total_amount"] == "20000.00"
    assert purchase["amount_paid"] == "1000.00"
    assert purchase["status"] == "partially_paid"
    assert len(purchase["payments"]) == 1
    assert purchase["payments"][0]["amount"] == "1000.00"

    supplier_profile = client.get(
        f"/api/v1/businesses/{business_id}/suppliers/{supplier_id}"
    ).get_json()
    assert supplier_profile["outstanding_balance"] == "19000.00"
    assert supplier_profile["purchase_history"][0]["reference_number"] == "PURCHASE-TEST-1"

    received = client.post(
        f"{base}/{purchase['id']}/receive",
        headers=csrf_headers,
    )
    assert received.status_code == 200
    assert received.get_json()["purchase"]["received_at"] is not None

    repeated = client.post(
        f"{base}/{purchase['id']}/receive",
        headers=csrf_headers,
    )
    assert repeated.status_code == 400

    paid = client.post(
        f"{base}/{purchase['id']}/payments",
        headers=csrf_headers,
        json={"amount": "19000.00", "payment_method": "bank_transfer"},
    )
    assert paid.status_code == 200
    assert paid.get_json()["purchase"]["status"] == "paid"
    assert len(paid.get_json()["purchase"]["payments"]) == 2
    assert paid.get_json()["purchase"]["payments"][1]["payment_method"] == "bank_transfer"

    cancelled = client.post(
        f"{base}/{purchase['id']}/cancel",
        headers=csrf_headers,
        json={"reason": "Supplier unable to fulfil purchase"},
    )
    assert cancelled.status_code == 200
    assert cancelled.get_json()["purchase"]["status"] == "cancelled"

    with app.app_context():
        product = db.session.get(Product, product_id)
        assert product.quantity_on_hand == 10


def test_membership_invitation_accept_revoke_and_role_changes(
    app, client, csrf_headers, monkeypatch
):
    import importlib

    memberships_module = importlib.import_module("app.routes.memberships")

    sent_invitations = []
    monkeypatch.setattr(
        memberships_module,
        "send_business_invitation_email",
        lambda email, business_name, role, url: sent_invitations.append(
            (email, business_name, role, url)
        ),
    )
    business_id = create_role_session(app, client)
    base = f"/api/v1/businesses/{business_id}/members"
    invited = client.post(
        f"{base}/invitations",
        headers=csrf_headers,
        json={"email": "invited@example.com", "role": "manager"},
    )
    assert invited.status_code == 201, invited.get_json()
    assert "acceptance_token" not in invited.get_json()
    raw_token = parse_qs(urlparse(sent_invitations[-1][3]).query)["token"][0]
    invitation_id = invited.get_json()["invitation"]["id"]

    members = client.get(base)
    assert members.status_code == 200
    assert members.get_json()["invitations"][0]["email"] == "invited@example.com"

    revoked = client.post(
        f"{base}/invitations/{invitation_id}/revoke",
        headers=csrf_headers,
    )
    assert revoked.status_code == 200

    acceptance = client.post(
        "/api/v1/businesses/invitations/accept",
        headers=csrf_headers,
        json={"token": raw_token},
    )
    assert acceptance.status_code == 400

    recreated = client.post(
        f"{base}/invitations",
        headers=csrf_headers,
        json={"email": "second@example.com", "role": "staff"},
    )
    assert recreated.status_code == 201
    invitation_id = recreated.get_json()["invitation"]["id"]
    old_token = parse_qs(urlparse(sent_invitations[-1][3]).query)["token"][0]
    resent = client.post(
        f"{base}/invitations/{invitation_id}/resend",
        headers=csrf_headers,
    )
    assert resent.status_code == 200
    assert "acceptance_token" not in resent.get_json()
    resent_token = parse_qs(urlparse(sent_invitations[-1][3]).query)["token"][0]
    assert resent_token != old_token

    invited_client = app.test_client()
    create_invited_user_session(app, invited_client, "second@example.com")
    invited_csrf = invited_client.get("/api/v1/auth/csrf").get_json()["csrf_token"]
    accepted = invited_client.post(
        "/api/v1/businesses/invitations/accept",
        headers={"X-CSRFToken": invited_csrf},
        json={"token": resent_token},
    )
    assert accepted.status_code == 200
    assert accepted.get_json()["business_id"] == business_id
    with app.app_context():
        member = db.session.execute(
            db.select(BusinessMembership).where(
                BusinessMembership.business_id == business_id,
                BusinessMembership.user_id == db.select(User.id).where(
                    User.email == "second@example.com"
                ).scalar_subquery(),
            )
        ).scalar_one()
        assert member.role == "staff"
        assert member.status == "active"


def test_recurring_expense_generation_deduplicates(app, client, csrf_headers):
    business_id = create_role_session(app, client)
    base = f"/api/v1/businesses/{business_id}/recurring-expenses"
    created = client.post(
        base,
        headers=csrf_headers,
        json={
            "category": "Transport",
            "description": "Weekly fuel",
            "amount": "5000.00",
            "payment_method": "cash",
            "frequency": "weekly",
            "next_run_at": "2026-11-28T00:00:00+00:00",
        },
    )
    assert created.status_code == 201, created.get_json()
    schedule_id = created.get_json()["recurring_expense"]["id"]

    first = client.post(
        f"{base}/{schedule_id}/generate",
        headers=csrf_headers,
    )
    assert first.status_code in {201, 202}
    second = client.post(
        f"{base}/{schedule_id}/generate",
        headers=csrf_headers,
    )
    assert second.status_code in {201, 202}

    with app.app_context():
        recurring = db.session.query(Expense).filter(
            Expense.business_id == business_id,
            Expense.recurring_key.is_not(None),
        ).all()
        assert len(recurring) == 1


def test_owner_can_change_member_role_and_suspend_access(app, client, csrf_headers):
    business_id = create_role_session(app, client)
    with app.app_context():
        user = User(
            email="managed-member@example.test",
            display_name="Managed Member",
            password_hash="unused",
        )
        member = BusinessMembership(
            business_id=business_id,
            user=user,
            role="staff",
            status="active",
        )
        db.session.add(member)
        db.session.commit()
        member_id = member.id

    changed = client.patch(
        f"/api/v1/businesses/{business_id}/members/{member_id}",
        headers=csrf_headers,
        json={"role": "manager"},
    )
    assert changed.status_code == 200
    assert changed.get_json()["member"]["role"] == "manager"
    suspended = client.patch(
        f"/api/v1/businesses/{business_id}/members/{member_id}",
        headers=csrf_headers,
        json={"status": "suspended"},
    )
    assert suspended.status_code == 200
    assert suspended.get_json()["member"]["status"] == "suspended"

    owner_member = client.get(
        f"/api/v1/businesses/{business_id}/members"
    ).get_json()["members"][0]
    owner_change = client.patch(
        f"/api/v1/businesses/{business_id}/members/{owner_member['id']}",
        headers=csrf_headers,
        json={"status": "suspended"},
    )
    assert owner_change.status_code == 400
