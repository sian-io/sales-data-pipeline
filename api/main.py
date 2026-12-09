from fastapi import FastAPI, Query
from datetime import datetime, timedelta
import random

NUM_CUSTOMERS = 160
NUM_SELLERS = 15
NUM_PROVIDERS = 12
NUM_PRODUCTS = 96

CATEGORIES = ['Electronics', 'Clothing', 'Tools', 'Toys', 'Home & Kitchen', 'Sports']

PRICE_RANGES = {
    'Electronics': (129, 1871),
    'Clothing': (19, 181),
    'Tools': (39, 761),
    'Toys': (14, 236),
    'Home & Kitchen': (29, 471),
    'Sports': (24, 376),
}

STATUS_WEIGHTS = [
    ('Pending', 22),
    ('Processing', 26),
    ('Shipped', 28),
    ('Delivered', 6),
    ('Cancelled', 13),
    ('Returned', 5),
]
STATUSES = [status for status, _ in STATUS_WEIGHTS]

PAYMENT_METHOD_WEIGHTS = [
    ('Credit Card', 44),
    ('Pix', 30),
    ('Debit Card', 11),
    ('Bank Transfer', 10),
    ('Cash', 5),
]
PAYMENT_METHODS = [method for method, _ in PAYMENT_METHOD_WEIGHTS]

ITEM_COUNT_WEIGHTS = [(1, 42), (2, 26), (3, 16), (4, 10), (5, 6)]
QUANTITY_WEIGHTS = [(1, 70), (2, 20), (3, 7), (4, 3)]
INSTALLMENT_WEIGHTS = [50, 20, 10, 6, 4, 3, 2, 2, 1, 1, 0.6, 0.4]

FREE_SHIPPING_THRESHOLD = 299.0
DISCOUNT_PROBABILITY = 0.25

app = FastAPI(
    title="Sales Generation API",
    description="A modular API for synthesizing daily OLTP-style sales pipeline data",
    version="2.0.0"
)

def get_yesterday_midnight() -> datetime:
    """Calculates and returns yesterday's datetime at midnight (00:00:00)."""
    return datetime.now().replace(
        hour=0, minute=0, second=0, microsecond=0
    ) - timedelta(days=1)


def category_for_product(product_id: int) -> str:
    """Resolves the category of a product from its id, mirroring the catalog seed logic."""
    return CATEGORIES[(product_id - 1) % len(CATEGORIES)]


def catalog_price_for_product(product_id: int) -> float:
    """Derives the base catalog price of a product using the same deterministic
    formula applied in db_init/init.sql, keeping order prices aligned with the
    product master data."""
    price_min, price_span = PRICE_RANGES[category_for_product(product_id)]
    base = price_min + (product_id * 7919) % price_span
    return round(base + ((product_id * 104729) % 100) / 100, 2)


def _weighted_choice(options: list[tuple], rng: random.Random):
    population, weights = zip(*options)
    return rng.choices(population, weights=weights)[0]


def generate_order_items(rng: random.Random) -> list[dict]:
    """Builds a realistic order composition with distinct products and occasional discounts."""
    item_count = _weighted_choice(ITEM_COUNT_WEIGHTS, rng)
    product_ids = rng.sample(range(1, NUM_PRODUCTS + 1), item_count)

    items = []
    for product_id in sorted(product_ids):
        quantity = _weighted_choice(QUANTITY_WEIGHTS, rng)
        unit_price = catalog_price_for_product(product_id)
        if rng.random() < DISCOUNT_PROBABILITY:
            unit_price = round(unit_price * rng.uniform(0.80, 0.95), 2)
        items.append({
            'product_id': product_id,
            'quantity': quantity,
            'unit_price': unit_price
        })
    return items


def generate_payment(subtotal: float, shipping_fee: float, status: str, ordered_at: datetime, rng: random.Random) -> dict:
    """Generates the payment record attached to an order, honoring status semantics."""
    method = _weighted_choice(PAYMENT_METHOD_WEIGHTS, rng)
    if method == 'Credit Card':
        installments = rng.choices(range(1, 13), weights=INSTALLMENT_WEIGHTS)[0]
    else:
        installments = 1

    amount = round(subtotal + shipping_fee, 2)
    paid_at = None if status in ('Pending', 'Cancelled') else ordered_at + timedelta(minutes=rng.randrange(5, 240))

    return {
        'method': method,
        'installments': installments,
        'amount': amount,
        'paid_at': paid_at.strftime('%Y-%m-%d %H:%M:%S') if paid_at else None
    }


def generate_single_record(yesterday_midnight: datetime, sequence: int) -> dict:
    """Generates a single randomized multi-item order for yesterday's window."""
    rng = random.Random()

    random_hour = min(max(int(rng.gauss(14, 4)), 0), 23)
    purchase_dt = yesterday_midnight + timedelta(
        hours=random_hour,
        minutes=rng.randrange(60),
        seconds=rng.randrange(60)
    )

    items = generate_order_items(rng)
    subtotal = round(sum(item['quantity'] * item['unit_price'] for item in items), 2)
    shipping_fee = 0.0 if subtotal >= FREE_SHIPPING_THRESHOLD else round(rng.uniform(9.9, 39.9), 2)

    status = _weighted_choice(STATUS_WEIGHTS, rng)

    shipped_at = None
    delivered_at = None
    if status in ('Shipped', 'Delivered', 'Returned'):
        shipped_at = purchase_dt + timedelta(hours=rng.uniform(2, 14))
        if status != 'Shipped':
            delivered_at = shipped_at + timedelta(hours=rng.uniform(12, 36))

    payment = generate_payment(subtotal, shipping_fee, status, purchase_dt, rng)

    return {
        'order_id': int(purchase_dt.strftime('%Y%m%d')) * 1000000 + sequence,
        'customer_id': rng.randint(1, NUM_CUSTOMERS),
        'seller_id': rng.randint(1, NUM_SELLERS),
        'status': status,
        'date': purchase_dt.strftime('%Y-%m-%d'),
        'time': purchase_dt.strftime('%H:%M:%S'),
        'shipped_at': shipped_at.strftime('%Y-%m-%d %H:%M:%S') if shipped_at else None,
        'delivered_at': delivered_at.strftime('%Y-%m-%d %H:%M:%S') if delivered_at else None,
        'shipping_fee': shipping_fee,
        'items': items,
        'payment': payment
    }


def generate_dataset_batch(size: int, yesterday_midnight: datetime) -> list[dict]:
    """Generates a batch of orders for a given dataset size."""
    return [
        generate_single_record(yesterday_midnight, sequence=sequence)
        for sequence in range(1, size + 1)
    ]


@app.get('/data')
def get_data(limit: int | None = Query(
    default=None,
    description="Optional parameter to force a specific order count for unit testing"
)):
    """API endpoint returning simulated orders placed during the last 24 hours.

    Each order references seeded customers, sellers and products by id and carries
    its line items plus payment details, mimicking an operational OLTP workload.

    If limit is specified, generates exactly that amount,
    If limit is None, falls back to randomized daily generation (1,000 to 8,000 orders).
    """
    yesterday = get_yesterday_midnight()

    num_orders = limit if limit is not None else random.randint(1000, 8000)

    return generate_dataset_batch(size=num_orders, yesterday_midnight=yesterday)
