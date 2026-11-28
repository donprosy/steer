from app import db
from app.models import Business, BusinessMembership, Supplier, User
from app.services.auth_service import create_session, utc_now


SUPPLIERS_URL = "/api/v1/businesses/{business_id}/suppliers"


def create_session_for_role(app, client, role="owner"):
    with app.app_context():
        user = User(
            email=f"supplier-{role}-{id(client)}@example.test",
            display_name="Supplier Tester",
            password_hash="unused",
            email_verified_at=utc_now(),
        )
        business = Business(name="Supplier Test Business")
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


def test_supplier_crud_search_and_isolation(app, client, csrf_headers):
    business_id = create_session_for_role(app, client)
    base = SUPPLIERS_URL.format(business_id=business_id)

    created = client.post(
        base,
        headers=csrf_headers,
        json={
            "full_name": "Amina Bello",
            "company_name": "Bello Wholesale",
            "phone": "08000000001",
            "email": "AMINA@example.com",
        },
    )
    assert created.status_code == 201, created.get_json()
    supplier = created.get_json()["supplier"]
    assert supplier["email"] == "amina@example.com"

    updated = client.patch(
        f"{base}/{supplier['id']}",
        headers=csrf_headers,
        json={"phone": "08000000002"},
    )
    assert updated.status_code == 200
    assert updated.get_json()["supplier"]["phone"] == "08000000002"

    listed = client.get(f"{base}?q=Bello")
    assert listed.status_code == 200
    assert listed.get_json()["pagination"]["total"] == 1

    with app.app_context():
        other_business = Business(name="Other Supplier Business")
        other_supplier = Supplier(
            business=other_business,
            full_name="Other Supplier",
            phone="09000000000",
        )
        db.session.add_all([other_business, other_supplier])
        db.session.commit()
        other_business_id = other_business.id
        other_supplier_id = other_supplier.id

    assert client.get(
        SUPPLIERS_URL.format(business_id=other_business_id)
    ).status_code == 404
    assert client.get(f"{base}/{other_supplier_id}").status_code == 404

    deleted = client.delete(
        f"{base}/{supplier['id']}",
        headers=csrf_headers,
    )
    assert deleted.status_code == 200
    assert deleted.get_json()["message"] == "Supplier archived."
    assert client.get(base).get_json()["pagination"]["total"] == 0
    archived = client.get(f"{base}?status=archived").get_json()
    assert archived["pagination"]["total"] == 1
    assert archived["suppliers"][0]["is_active"] is False
    restored = client.post(
        f"{base}/{supplier['id']}/restore",
        headers=csrf_headers,
        json={},
    )
    assert restored.status_code == 200
    assert restored.get_json()["supplier"]["is_active"] is True


def test_supplier_staff_permissions(app, client, csrf_headers):
    business_id = create_session_for_role(app, client, role="staff")
    base = SUPPLIERS_URL.format(business_id=business_id)

    assert client.get(base).status_code == 200
    assert client.post(
        base,
        headers=csrf_headers,
        json={"full_name": "Staff Supplier"},
    ).status_code == 403
