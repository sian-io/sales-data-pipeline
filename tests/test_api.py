import datetime as dt

from fastapi.testclient import TestClient

from api.main import app

client = TestClient(app)


def test_health_endpoint():
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_customers_endpoint_schema_and_count():
    resp = client.get("/customers")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 100
    assert len({c["customer_id"] for c in data}) == 100
    assert set(data[0].keys()) == {
        "customer_id", "tax_id", "first_name", "last_name", "email",
        "phone", "birth_date", "segment", "city", "state", "country", "created_at",
    }
    for c in data:
        assert len(c["state"]) == 2 and c["state"].isupper()
        assert dt.date.fromisoformat(c["birth_date"]) <= dt.date(2005, 12, 31)
        assert c["segment"] in {"Retail", "Premium", "Wholesale"}


def test_sellers_endpoint_schema_and_count():
    resp = client.get("/sellers")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 15
    assert len({s["seller_id"] for s in data}) == 15
    assert set(data[0].keys()) == {
        "seller_id", "first_name", "last_name", "email", "phone",
        "hire_date", "region", "is_active", "created_at",
    }
    today = dt.datetime.now(dt.timezone.utc).date()
    for s in data:
        assert dt.date.fromisoformat(s["hire_date"]) <= today
        assert s["region"] in {"North", "Northeast", "Center-West", "Southeast", "South"}


def test_products_embeds_category_and_provider():
    resp = client.get("/products?date=2026-02-10")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 48
    p = data[0]
    assert set(p["category"].keys()) == {"category_id", "name"}
    assert set(p["provider"].keys()) == {
        "provider_id", "tax_id", "legal_name", "trade_name", "contact_name",
        "email", "phone", "city", "state", "country", "created_at",
    }
    assert len({prod["category"]["category_id"] for prod in data}) == 6
    assert len({prod["provider"]["provider_id"] for prod in data}) == 12
    for prod in data:
        assert prod["price"] > prod["cost"] >= 0
        assert len(prod["provider"]["state"]) == 2 and prod["provider"]["state"].isupper()


def test_products_price_changes_across_month_boundary():
    even_month = {p["product_id"]: p for p in client.get("/products?date=2026-02-28").json()}
    odd_month = {p["product_id"]: p for p in client.get("/products?date=2026-03-01").json()}
    changed = [pid for pid in even_month if even_month[pid]["price"] != odd_month[pid]["price"]]
    unchanged = [pid for pid in even_month if even_month[pid]["price"] == odd_month[pid]["price"]]
    assert len(changed) == 16  # product_id % 3 == 0 out of 48
    assert len(unchanged) == 32
    for pid in changed:
        assert odd_month[pid]["price"] == round(even_month[pid]["price"] * 1.10, 2)
        assert odd_month[pid]["cost"] == round(even_month[pid]["cost"] * 1.06, 2)
        assert odd_month[pid]["price"] > odd_month[pid]["cost"]


def test_orders_deterministic_for_date_and_aligned_with_catalog():
    r1 = client.get("/orders?date=2026-03-05&limit=10").json()
    r2 = client.get("/orders?date=2026-03-05&limit=10").json()
    assert r1 == r2
    catalog = {p["product_id"]: p["price"] for p in client.get("/products?date=2026-03-05").json()}
    for order in r1:
        assert str(order["order_id"]).startswith("20260305")
        assert order["ordered_at"].startswith("2026-03-05 ")
        subtotal = round(sum(i["quantity"] * i["unit_price"] for i in order["items"]), 2)
        assert order["payment"]["amount"] == round(subtotal + order["shipping_fee"], 2)
        for item in order["items"]:
            assert item["unit_price"] <= catalog[item["product_id"]]

        ordered_dt = dt.datetime.strptime(order["ordered_at"], "%Y-%m-%d %H:%M:%S")
        if order["shipped_at"] is not None:
            shipped_dt = dt.datetime.strptime(order["shipped_at"], "%Y-%m-%d %H:%M:%S")
            assert ordered_dt <= shipped_dt
            if order["delivered_at"] is not None:
                delivered_dt = dt.datetime.strptime(order["delivered_at"], "%Y-%m-%d %H:%M:%S")
                assert shipped_dt <= delivered_dt
        if order["status"] in ("Pending", "Cancelled"):
            assert order["payment"]["paid_at"] is None
        else:
            assert order["payment"]["paid_at"] is not None


def test_orders_default_count_and_invalid_params():
    default_resp = client.get("/orders?date=2026-03-05")
    assert default_resp.status_code == 200
    assert 80 <= len(default_resp.json()) <= 150


def test_orders_invalid_params_return_422():
    assert client.get("/orders?date=not-a-date").status_code == 422
    assert client.get("/orders?limit=0").status_code == 422
    assert client.get("/orders?limit=5001").status_code == 422


def test_legacy_data_endpoint_removed():
    assert client.get("/data").status_code == 404
