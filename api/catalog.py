import datetime as dt

NUM_CUSTOMERS = 100
NUM_SELLERS = 15
NUM_PRODUCTS = 48

CATEGORIES = (
    "Electronics",
    "Clothing",
    "Tools",
    "Toys",
    "Home & Kitchen",
    "Sports",
)

SEGMENTS = ("Retail", "Premium", "Wholesale")
REGIONS = ("North", "Northeast", "Center-West", "Southeast", "South")
STATUSES = ("Pending", "Processing", "Shipped", "Delivered", "Cancelled", "Returned")
PAYMENT_METHODS = ("Credit Card", "Pix", "Debit Card", "Bank Transfer", "Cash")

_LOCATIONS = (
    ("Sao Paulo", "SP"),
    ("Rio de Janeiro", "RJ"),
    ("Belo Horizonte", "MG"),
    ("Curitiba", "PR"),
    ("Florianopolis", "SC"),
    ("Porto Alegre", "RS"),
    ("Salvador", "BA"),
    ("Recife", "PE"),
    ("Fortaleza", "CE"),
    ("Goiania", "GO"),
    ("Brasilia", "DF"),
    ("Manaus", "AM"),
)

_FIRST_NAMES = (
    "Ana", "Bruno", "Carla", "Diego", "Elena", "Felipe", "Gabriela", "Henrique",
    "Isabela", "Joao", "Karina", "Lucas", "Mariana", "Nicolas", "Olivia", "Pedro",
    "Rafaela", "Samuel", "Tatiana", "Vitor",
)

_LAST_NAMES = (
    "Silva", "Santos", "Oliveira", "Souza", "Rodrigues", "Ferreira", "Alves",
    "Pereira", "Lima", "Gomes", "Costa", "Ribeiro", "Martins", "Carvalho", "Rocha",
)

_PRICE_RANGES = {
    "Electronics": (199, 1200),
    "Clothing": (49, 250),
    "Tools": (79, 550),
    "Toys": (39, 180),
    "Home & Kitchen": (59, 400),
    "Sports": (49, 320),
}

_PRODUCT_NOUNS = {
    "Electronics": ("Headphones", "Keyboard", "Monitor", "Speaker", "Charger", "Webcam", "Mouse", "Tablet"),
    "Clothing": ("Jacket", "T-Shirt", "Jeans", "Sneakers", "Hoodie", "Cap", "Shirt", "Shorts"),
    "Tools": ("Drill", "Wrench Set", "Hammer", "Saw", "Screwdriver Kit", "Level", "Pliers", "Tape Measure"),
    "Toys": ("Building Blocks", "Board Game", "Puzzle", "Action Figure", "RC Car", "Plush Bear", "Doll", "Art Kit"),
    "Home & Kitchen": ("Blender", "Coffee Maker", "Knife Set", "Pan Set", "Toaster", "Kettle", "Lamp", "Mug Set"),
    "Sports": ("Yoga Mat", "Dumbbell", "Running Belt", "Water Bottle", "Jump Rope", "Backpack", "Helmet", "Ball"),
}

PROVIDERS = tuple(
    {
        "provider_id": i,
        "tax_id": f"{10 + i:02d}.{200 + i * 7:03d}.{300 + i * 11:03d}/0001-{10 + i:02d}",
        "legal_name": f"Fornecedor {i:02d} Comercio Ltda",
        "trade_name": f"SupplyCo {i:02d}",
        "contact_name": f"{_FIRST_NAMES[(i - 1) % len(_FIRST_NAMES)]} {_LAST_NAMES[(i * 3) % len(_LAST_NAMES)]}",
        "email": f"contact@supplyco{i:02d}.example.com",
        "phone": f"+55-11-9{1000 + i:04d}-{2000 + i:04d}",
        "city": _LOCATIONS[(i - 1) % len(_LOCATIONS)][0],
        "state": _LOCATIONS[(i - 1) % len(_LOCATIONS)][1],
        "country": "Brazil",
        "created_at": f"2023-{(i - 1) % 12 + 1:02d}-{(i * 2) % 28 + 1:02d} 09:00:00",
    }
    for i in range(1, 13)
)


def get_customers() -> list[dict]:
    """Returns the deterministic master list of 100 customers."""
    customers = []
    for customer_id in range(1, NUM_CUSTOMERS + 1):
        first_name = _FIRST_NAMES[(customer_id - 1) % len(_FIRST_NAMES)]
        last_name = _LAST_NAMES[(customer_id * 3) % len(_LAST_NAMES)]
        city, state = _LOCATIONS[(customer_id - 1) % len(_LOCATIONS)]
        birth_year = 1970 + (customer_id * 7) % 36  # 1970..2005
        birth_month = (customer_id - 1) % 12 + 1
        birth_day = (customer_id * 5) % 28 + 1
        customers.append({
            "customer_id": customer_id,
            "tax_id": f"{100 + customer_id:03d}.{200 + (customer_id * 3) % 700:03d}.{300 + (customer_id * 7) % 600:03d}-{customer_id % 100:02d}",
            "first_name": first_name,
            "last_name": last_name,
            "email": f"{first_name.lower()}.{last_name.lower()}.{customer_id}@example.com",
            "phone": f"+55-11-9{3000 + customer_id:04d}-{4000 + customer_id:04d}",
            "birth_date": dt.date(birth_year, birth_month, birth_day).isoformat(),
            "segment": SEGMENTS[(customer_id - 1) % len(SEGMENTS)],
            "city": city,
            "state": state,
            "country": "Brazil",
            "created_at": f"2024-{(customer_id - 1) % 12 + 1:02d}-{(customer_id * 3) % 28 + 1:02d} 10:00:00",
        })
    return customers


def get_sellers() -> list[dict]:
    """Returns the deterministic master list of 15 sellers."""
    sellers = []
    for seller_id in range(1, NUM_SELLERS + 1):
        first_name = _FIRST_NAMES[(seller_id + 4) % len(_FIRST_NAMES)]
        last_name = _LAST_NAMES[(seller_id * 2) % len(_LAST_NAMES)]
        hire_year = 2020 + (seller_id % 5)  # 2020..2024
        hire_month = (seller_id - 1) % 12 + 1
        hire_day = (seller_id * 4) % 28 + 1
        sellers.append({
            "seller_id": seller_id,
            "first_name": first_name,
            "last_name": last_name,
            "email": f"seller.{seller_id:02d}@example.com",
            "phone": f"+55-11-9{5000 + seller_id:04d}-{6000 + seller_id:04d}",
            "hire_date": dt.date(hire_year, hire_month, hire_day).isoformat(),
            "region": REGIONS[(seller_id - 1) % len(REGIONS)],
            "is_active": seller_id % 10 != 0,
            "created_at": f"{hire_year}-{hire_month:02d}-{hire_day:02d} 08:30:00",
        })
    return sellers


def get_products(target_date: dt.date) -> list[dict]:
    """Returns the 48-product catalog with deterministic monthly SCD2 revisions.

    In odd months since 2025-01, every product with product_id % 3 == 0 has its
    price raised by 10% and its cost raised by 6%.
    """
    is_odd_month = ((target_date.year - 2025) * 12 + target_date.month) % 2 == 1
    products = []
    for product_id in range(1, NUM_PRODUCTS + 1):
        category_idx = (product_id - 1) % len(CATEGORIES)
        category_name = CATEGORIES[category_idx]
        noun_idx = (product_id - 1) // len(CATEGORIES)
        noun = _PRODUCT_NOUNS[category_name][noun_idx]

        price_min, price_span = _PRICE_RANGES[category_name]
        base_price = round(price_min + (product_id * 7919) % price_span + ((product_id * 104729) % 100) / 100, 2)
        base_cost = round(base_price * (0.45 + (product_id % 5) * 0.05), 2)

        if is_odd_month and product_id % 3 == 0:
            price = round(base_price * 1.10, 2)
            cost = round(base_cost * 1.06, 2)
        else:
            price = base_price
            cost = base_cost

        provider = dict(PROVIDERS[(product_id - 1) % len(PROVIDERS)])
        products.append({
            "product_id": product_id,
            "sku": f"SKU-{product_id:04d}",
            "name": f"{category_name} {noun} {noun_idx + 1}",
            "description": f"Standard {noun.lower()} in the {category_name} category.",
            "cost": cost,
            "price": price,
            "is_active": True,
            "category": {
                "category_id": category_idx + 1,
                "name": category_name,
            },
            "provider": provider,
        })
    return products
