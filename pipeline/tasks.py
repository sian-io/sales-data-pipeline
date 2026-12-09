from sqlalchemy import create_engine
import pandas as pd
import requests
import json
import os

DEFAULT_API_URL = 'http://api:8000/data'
DEFAULT_RAW_DATA_PATH = '/tmp/sales_data_raw.json'
DEFAULT_PROCESSED_DATA_PATH = '/tmp/sales_data_processed'
DEFAULT_DB_CONN = 'postgresql+psycopg2://admin:admin@postgres:5432/pipeline_db'

ORDER_COLUMNS = [
    'id', 'customer_id', 'seller_id', 'status', 'ordered_at',
    'shipped_at', 'delivered_at', 'shipping_fee', 'total_amount'
]
ORDER_ITEM_COLUMNS = ['order_id', 'product_id', 'quantity', 'unit_price']
PAYMENT_COLUMNS = ['order_id', 'method', 'installments', 'amount', 'paid_at']

TARGET_TABLES = ('orders', 'order_items', 'payments')


def extract_data(url: str = DEFAULT_API_URL, output_path: str = DEFAULT_RAW_DATA_PATH) -> None:
    """Fetches raw sales data from the REST API and stores it locally as a raw JSON file."""
    response = requests.get(url)
    response.raise_for_status()
    data = response.json()

    with open(output_path, 'w') as f:
        json.dump(data, f)


def _parse_timestamp(value: str | None) -> pd.Timestamp:
    return pd.to_datetime(value) if value else pd.NaT


def _flatten_records(raw_orders: list[dict]) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Normalizes the nested API payload into flat order, order item and payment frames."""
    order_rows, item_rows, payment_rows = [], [], []

    for record in raw_orders:
        ordered_at = _parse_timestamp(f"{record['date']} {record['time']}")
        order_rows.append({
            'id': record['order_id'],
            'customer_id': record['customer_id'],
            'seller_id': record['seller_id'],
            'status': record['status'],
            'ordered_at': ordered_at,
            'shipped_at': _parse_timestamp(record.get('shipped_at')),
            'delivered_at': _parse_timestamp(record.get('delivered_at')),
            'shipping_fee': float(record['shipping_fee'])
        })
        for item in record['items']:
            item_rows.append({
                'order_id': record['order_id'],
                'product_id': item['product_id'],
                'quantity': int(item['quantity']),
                'unit_price': float(item['unit_price'])
            })
        payment = record['payment']
        payment_rows.append({
            'order_id': record['order_id'],
            'method': payment['method'],
            'installments': int(payment['installments']),
            'amount': float(payment['amount']),
            'paid_at': _parse_timestamp(payment.get('paid_at'))
        })

    orders_df = pd.DataFrame(order_rows, columns=ORDER_COLUMNS)
    items_df = pd.DataFrame(item_rows, columns=ORDER_ITEM_COLUMNS)
    payments_df = pd.DataFrame(payment_rows, columns=PAYMENT_COLUMNS)

    return orders_df, items_df, payments_df


def transform_data(input_path: str = DEFAULT_RAW_DATA_PATH, output_path: str = DEFAULT_PROCESSED_DATA_PATH) -> None:
    """Reads raw JSON orders, cleans and formats the features, and exports the
    order, item and payment datasets to compressed Parquet files."""
    with open(input_path, 'r') as f:
        raw_orders = json.load(f)

    orders_df, items_df, payments_df = _flatten_records(raw_orders)

    kept_ids = orders_df.loc[orders_df['status'] != 'Cancelled', 'id']
    orders_df = orders_df[orders_df['status'] != 'Cancelled']
    items_df = items_df[items_df['order_id'].isin(kept_ids)]
    payments_df = payments_df[payments_df['order_id'].isin(kept_ids)]

    line_totals = (items_df['quantity'] * items_df['unit_price']).groupby(items_df['order_id']).sum()
    orders_df = orders_df.merge(line_totals.rename('items_total'), left_on='id', right_index=True, how='left')
    orders_df['total_amount'] = (orders_df['items_total'].fillna(0) + orders_df['shipping_fee']).round(2)
    orders_df = orders_df.drop(columns=['items_total'])

    orders_df = orders_df.sort_values(by='ordered_at').reset_index(drop=True)

    os.makedirs(output_path, exist_ok=True)
    orders_df.to_parquet(os.path.join(output_path, 'orders.parquet'))
    items_df.to_parquet(os.path.join(output_path, 'order_items.parquet'))
    payments_df.to_parquet(os.path.join(output_path, 'payments.parquet'))


def load_data(input_path: str = DEFAULT_PROCESSED_DATA_PATH, db_conn: str = DEFAULT_DB_CONN) -> None:
    """Reads the processed Parquet datasets and appends them to the PostgreSQL
    treated.orders, treated.order_items and treated.payments tables."""
    orders_df = pd.read_parquet(os.path.join(input_path, 'orders.parquet'))

    if orders_df.empty:
        raise ValueError('DataFrame is empty. No data to load into PostgreSQL.')

    items_df = pd.read_parquet(os.path.join(input_path, 'order_items.parquet'))
    payments_df = pd.read_parquet(os.path.join(input_path, 'payments.parquet'))

    engine = create_engine(db_conn)

    orders_df.to_sql('orders', engine, schema='treated', if_exists='append', index=False)
    items_df.to_sql('order_items', engine, schema='treated', if_exists='append', index=False)
    payments_df.to_sql('payments', engine, schema='treated', if_exists='append', index=False)
