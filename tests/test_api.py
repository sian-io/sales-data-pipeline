import pytest
from datetime import datetime
from fastapi.testclient import TestClient
from api.main import (
    app,
    CATEGORIES,
    STATUSES,
    PAYMENT_METHODS,
    NUM_CUSTOMERS,
    NUM_SELLERS,
    NUM_PRODUCTS,
    PRICE_RANGES,
    FREE_SHIPPING_THRESHOLD,
    get_yesterday_midnight,
    category_for_product,
    catalog_price_for_product,
    generate_single_record,
    generate_dataset_batch
)

client = TestClient(app)

# PYTHON UNIT TESTS

def test_get_yesterday_midnight():
    """Validates that yesterday's date calculator returns correct midnight hours."""
    midnight_dt = get_yesterday_midnight()
    assert midnight_dt.hour == 0
    assert midnight_dt.minute == 0
    assert midnight_dt.second == 0
    assert midnight_dt.microsecond == 0

    # Must be between 1 and 2 days offset from current time
    time_difference = datetime.now() - midnight_dt
    assert 1 <= time_difference.days < 2


def test_category_for_product_follows_seed_layout():
    """Validates that category assignment mirrors the round-robin seed logic."""
    assert category_for_product(1) == CATEGORIES[0]
    assert category_for_product(len(CATEGORIES)) == CATEGORIES[-1]
    assert category_for_product(len(CATEGORIES) + 1) == CATEGORIES[0]
    assert category_for_product(NUM_PRODUCTS) == CATEGORIES[(NUM_PRODUCTS - 1) % len(CATEGORIES)]


def test_catalog_price_matches_shared_formula():
    """Validates that catalog pricing replicates the deterministic formula from init.sql."""
    product_id = 7
    price_min, price_span = PRICE_RANGES[category_for_product(product_id)]
    expected = price_min + (product_id * 7919) % price_span + ((product_id * 104729) % 100) / 100
    assert catalog_price_for_product(product_id) == round(expected, 2)


def test_catalog_prices_stay_within_category_bounds():
    """Validates that every product base price falls inside its category range."""
    for product_id in range(1, NUM_PRODUCTS + 1):
        price_min, price_span = PRICE_RANGES[category_for_product(product_id)]
        price = catalog_price_for_product(product_id)
        assert price_min <= price <= price_min + price_span + 1
        assert round(price, 2) == price


def test_generate_single_record_valid_structure():
    """Validates that a single order contains all expected fields and formats."""
    yesterday = get_yesterday_midnight()
    record = generate_single_record(yesterday_midnight=yesterday, sequence=1)

    expected_keys = {
        'order_id', 'customer_id', 'seller_id', 'status', 'date', 'time',
        'shipped_at', 'delivered_at', 'shipping_fee', 'items', 'payment'
    }
    assert set(record.keys()) == expected_keys

    assert record['status'] in STATUSES
    assert 1 <= record['customer_id'] <= NUM_CUSTOMERS
    assert 1 <= record['seller_id'] <= NUM_SELLERS

    datetime.strptime(record['date'], '%Y-%m-%d')
    datetime.strptime(record['time'], '%H:%M:%S')

    assert isinstance(record['items'], list)
    assert 1 <= len(record['items']) <= 5
    assert len({item['product_id'] for item in record['items']}) == len(record['items'])
    for item in record['items']:
        assert set(item.keys()) == {'product_id', 'quantity', 'unit_price'}
        assert 1 <= item['product_id'] <= NUM_PRODUCTS
        assert 1 <= item['quantity'] <= 4
        assert item['unit_price'] > 0

    payment = record['payment']
    assert set(payment.keys()) == {'method', 'installments', 'amount', 'paid_at'}
    assert payment['method'] in PAYMENT_METHODS
    assert 1 <= payment['installments'] <= 12

    subtotal = round(sum(item['quantity'] * item['unit_price'] for item in record['items']), 2)
    assert payment['amount'] == round(subtotal + record['shipping_fee'], 2)
    if record['shipping_fee'] > 0:
        assert subtotal < FREE_SHIPPING_THRESHOLD

    if record['delivered_at']:
        assert record['shipped_at']
        assert datetime.strptime(record['delivered_at'], '%Y-%m-%d %H:%M:%S') > datetime.strptime(record['shipped_at'], '%Y-%m-%d %H:%M:%S')


def test_generate_single_record_order_id_is_day_scoped():
    """Validates that order ids are unique, sequential and prefixed by yesterday's date."""
    yesterday = get_yesterday_midnight()
    prefix = int(yesterday.strftime('%Y%m%d')) * 1000000

    first = generate_single_record(yesterday_midnight=yesterday, sequence=41)
    second = generate_single_record(yesterday_midnight=yesterday, sequence=42)

    assert first['order_id'] == prefix + 41
    assert second['order_id'] == prefix + 42


def test_generate_dataset_batch():
    """Validates that the batch generator outputs correct lengths and array types."""
    yesterday = get_yesterday_midnight()
    batch_size = 5
    batch = generate_dataset_batch(size=batch_size, yesterday_midnight=yesterday)

    assert len(batch) == batch_size
    assert isinstance(batch, list)
    assert all(isinstance(rec, dict) for rec in batch)
    assert len({rec['order_id'] for rec in batch}) == batch_size


# INTEGRATION & ENDPOINT TESTS

def test_get_data_success_with_limit_override():
    """Validates that endpoint responds instantly with HTTP 200 when limit override is supplied."""
    response = client.get("/data?limit=10")
    assert response.status_code == 200

    data = response.json()
    assert isinstance(data, list)
    assert len(data) == 10  # Verifies override constraint works


def test_get_data_schema_and_constraints_fast():
    """Validates schema fields and constraints using a lightweight micro-payload."""
    response = client.get("/data?limit=3")
    assert response.status_code == 200
    data = response.json()

    sample_record = data[0]
    expected_keys = {
        'order_id', 'customer_id', 'seller_id', 'status', 'date', 'time',
        'shipped_at', 'delivered_at', 'shipping_fee', 'items', 'payment'
    }
    assert set(sample_record.keys()) == expected_keys

    assert isinstance(sample_record['order_id'], int)
    assert isinstance(sample_record['customer_id'], int)
    assert 1 <= sample_record['customer_id'] <= NUM_CUSTOMERS
    assert isinstance(sample_record['seller_id'], int)
    assert 1 <= sample_record['seller_id'] <= NUM_SELLERS
    assert sample_record['status'] in STATUSES
    assert isinstance(sample_record['shipping_fee'], float)
    assert sample_record['shipping_fee'] >= 0

    nested_item = sample_record['items'][0]
    assert set(nested_item.keys()) == {'product_id', 'quantity', 'unit_price'}
    assert isinstance(nested_item['product_id'], int)
    assert 1 <= nested_item['product_id'] <= NUM_PRODUCTS
    assert isinstance(nested_item['unit_price'], (int, float))

    nested_payment = sample_record['payment']
    assert nested_payment['method'] in PAYMENT_METHODS
    assert isinstance(nested_payment['installments'], int)
    assert isinstance(nested_payment['amount'], (int, float))
