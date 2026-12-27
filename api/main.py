import datetime as dt
import random

from fastapi import FastAPI, Query

from api.catalog import (
    NUM_CUSTOMERS,
    NUM_PRODUCTS,
    NUM_SELLERS,
    PAYMENT_METHODS,
    STATUSES,
    get_customers,
    get_products,
    get_sellers,
)

FREE_SHIPPING_THRESHOLD = 299.0
DISCOUNT_PROBABILITY = 0.25

app = FastAPI(
    title="Sales Generation API",
    description="Deterministic multi-endpoint source of truth for the sales data pipeline",
    version="3.0.0",
)


def _yesterday_utc() -> dt.date:
    return dt.datetime.now(dt.timezone.utc).date() - dt.timedelta(days=1)


def _fmt_ts(value: dt.datetime | None) -> str | None:
    return value.strftime("%Y-%m-%d %H:%M:%S") if value is not None else None


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/customers")
def list_customers():
    return get_customers()


@app.get("/sellers")
def list_sellers():
    return get_sellers()


@app.get("/products")
def list_products(date: dt.date | None = Query(default=None)):
    return get_products(date or _yesterday_utc())


@app.get("/orders")
def list_orders(
    date: dt.date | None = Query(default=None),
    limit: int | None = Query(default=None, ge=1, le=5000),
):
    target_date = date or _yesterday_utc()
    catalog_prices = {p["product_id"]: p["price"] for p in get_products(target_date)}

    rng = random.Random(target_date.toordinal())
    order_count = limit if limit is not None else rng.randint(80, 150)
    day_prefix = int(target_date.strftime("%Y%m%d")) * 1000000

    orders = []
    for sequence in range(1, order_count + 1):
        ordered_at = dt.datetime(
            target_date.year,
            target_date.month,
            target_date.day,
            rng.randint(0, 23),
            rng.randint(0, 59),
            rng.randint(0, 59),
        )

        item_count = rng.randint(1, 4)
        product_ids = sorted(rng.sample(range(1, NUM_PRODUCTS + 1), item_count))
        items = []
        for product_id in product_ids:
            quantity = rng.randint(1, 3)
            unit_price = catalog_prices[product_id]
            if rng.random() < DISCOUNT_PROBABILITY:
                unit_price = round(unit_price * 0.90, 2)
            items.append({
                "product_id": product_id,
                "quantity": quantity,
                "unit_price": unit_price,
            })

        subtotal = round(sum(i["quantity"] * i["unit_price"] for i in items), 2)
        shipping_fee = 0.0 if subtotal >= FREE_SHIPPING_THRESHOLD else round(rng.uniform(9.90, 39.90), 2)
        status = rng.choice(STATUSES)

        shipped_at = None
        delivered_at = None
        if status in ("Shipped", "Delivered", "Returned"):
            shipped_at = ordered_at + dt.timedelta(hours=rng.randint(2, 24))
            if status in ("Delivered", "Returned"):
                delivered_at = shipped_at + dt.timedelta(hours=rng.randint(12, 72))

        method = rng.choice(PAYMENT_METHODS)
        installments = rng.randint(1, 12) if method == "Credit Card" else 1
        paid_at = (
            None
            if status in ("Pending", "Cancelled")
            else ordered_at + dt.timedelta(minutes=rng.randint(5, 240))
        )

        orders.append({
            "order_id": day_prefix + sequence,
            "customer_id": rng.randint(1, NUM_CUSTOMERS),
            "seller_id": rng.randint(1, NUM_SELLERS),
            "status": status,
            "ordered_at": _fmt_ts(ordered_at),
            "shipped_at": _fmt_ts(shipped_at),
            "delivered_at": _fmt_ts(delivered_at),
            "shipping_fee": shipping_fee,
            "items": items,
            "payment": {
                "method": method,
                "installments": installments,
                "amount": round(subtotal + shipping_fee, 2),
                "paid_at": _fmt_ts(paid_at),
            },
        })

    return orders
