DROP SCHEMA IF EXISTS treated CASCADE;
CREATE SCHEMA treated;

CREATE TABLE treated.categories (
    id SMALLINT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE
);

CREATE TABLE treated.providers (
    id SMALLINT PRIMARY KEY,
    tax_id CHAR(14) NOT NULL UNIQUE,
    legal_name TEXT NOT NULL,
    trade_name TEXT NOT NULL UNIQUE,
    contact_name TEXT NOT NULL,
    email TEXT NOT NULL,
    phone TEXT NOT NULL,
    city TEXT NOT NULL,
    state CHAR(2) NOT NULL,
    country TEXT NOT NULL DEFAULT 'Brazil',
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE treated.customers (
    id SERIAL PRIMARY KEY,
    tax_id CHAR(11) NOT NULL UNIQUE,
    first_name TEXT NOT NULL,
    last_name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    phone TEXT NOT NULL,
    birth_date DATE NOT NULL CHECK (birth_date <= CURRENT_DATE - INTERVAL '18 years'),
    segment TEXT NOT NULL CHECK (segment IN ('Retail', 'Premium', 'Wholesale')),
    city TEXT NOT NULL,
    state CHAR(2) NOT NULL,
    country TEXT NOT NULL DEFAULT 'Brazil',
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE treated.sellers (
    id SERIAL PRIMARY KEY,
    first_name TEXT NOT NULL,
    last_name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    phone TEXT NOT NULL,
    hire_date DATE NOT NULL CHECK (hire_date <= CURRENT_DATE),
    region TEXT NOT NULL CHECK (region IN ('North', 'Northeast', 'Center-West', 'Southeast', 'South')),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE treated.products (
    id INTEGER PRIMARY KEY,
    sku TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    description TEXT,
    category_id SMALLINT NOT NULL REFERENCES treated.categories(id),
    provider_id SMALLINT NOT NULL REFERENCES treated.providers(id),
    cost NUMERIC(10, 2) NOT NULL CHECK (cost >= 0),
    price NUMERIC(10, 2) NOT NULL CHECK (price > 0 AND price > cost),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE treated.orders (
    id BIGINT PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES treated.customers(id),
    seller_id INTEGER NOT NULL REFERENCES treated.sellers(id),
    status TEXT NOT NULL CHECK (status IN ('Pending', 'Processing', 'Shipped', 'Delivered', 'Cancelled', 'Returned')),
    ordered_at TIMESTAMP NOT NULL,
    shipped_at TIMESTAMP,
    delivered_at TIMESTAMP,
    shipping_fee NUMERIC(8, 2) NOT NULL DEFAULT 0 CHECK (shipping_fee >= 0),
    total_amount NUMERIC(12, 2) NOT NULL CHECK (total_amount > 0),
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    CHECK (delivered_at IS NULL OR delivered_at >= shipped_at),
    CHECK (shipped_at IS NULL OR shipped_at >= ordered_at)
);

CREATE TABLE treated.order_items (
    id BIGSERIAL PRIMARY KEY,
    order_id BIGINT NOT NULL REFERENCES treated.orders(id) ON DELETE CASCADE,
    product_id INTEGER NOT NULL REFERENCES treated.products(id),
    quantity SMALLINT NOT NULL CHECK (quantity BETWEEN 1 AND 100),
    unit_price NUMERIC(10, 2) NOT NULL CHECK (unit_price >= 0),
    revenue NUMERIC(12, 2) GENERATED ALWAYS AS (quantity * unit_price) STORED,
    UNIQUE (order_id, product_id)
);

CREATE TABLE treated.payments (
    id BIGSERIAL PRIMARY KEY,
    order_id BIGINT NOT NULL UNIQUE REFERENCES treated.orders(id) ON DELETE CASCADE,
    method TEXT NOT NULL CHECK (method IN ('Credit Card', 'Debit Card', 'Pix', 'Bank Transfer', 'Cash')),
    installments SMALLINT NOT NULL DEFAULT 1 CHECK (installments BETWEEN 1 AND 24),
    amount NUMERIC(12, 2) NOT NULL CHECK (amount >= 0),
    paid_at TIMESTAMP,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

INSERT INTO treated.categories (id, name) VALUES
    (1, 'Electronics'),
    (2, 'Clothing'),
    (3, 'Tools'),
    (4, 'Toys'),
    (5, 'Home & Kitchen'),
    (6, 'Sports');

INSERT INTO treated.providers (id, tax_id, legal_name, trade_name, contact_name, email, phone, city, state, country, created_at)
SELECT
    v.id,
    lpad(((v.id * 104729) % 99999999999999)::text, 14, '0'),
    v.legal_name,
    v.trade_name,
    v.contact_name,
    'contato@' || v.slug || '.com.br',
    '+55 (' || lpad(v.area_code::text, 2, '0') || ') ' || lpad(((v.id * 3571) % 90000000 + 30000000)::text, 8, '0'),
    v.city,
    v.state,
    'Brazil',
    TIMESTAMP '2019-01-01' + make_interval(days => v.id * 41)
FROM (VALUES
    (1, 'TechSource Componentes Eletronicos LTDA', 'TechSource', 'techsource', 11, 'Marcos Andrade', 'Sao Paulo', 'SP'),
    (2, 'Global Parts Importadora LTDA', 'GlobalParts', 'globalparts', 41, 'Renata Coelho', 'Manaus', 'AM'),
    (3, 'Varejo Max Distribuicao LTDA', 'VarejoMax', 'varejomax', 11, 'Paulo Nakamura', 'Guarulhos', 'SP'),
    (4, 'Textil Sul Malhas LTDA', 'TextilSul', 'textilsul', 47, 'Juliana Werner', 'Blumenau', 'SC'),
    (5, 'Ferramentas Uniao Metalurgica LTDA', 'FerrUniao', 'ferruniao', 19, 'Sergio Battista', 'Campinas', 'SP'),
    (6, 'Brinquedos e Cia Import LTDA', 'B&C Toys', 'bctoys', 16, 'Daniela Prado', 'Ribeirao Preto', 'SP'),
    (7, 'Casa e Mesa Atacado LTDA', 'CasaMesa', 'casamesa', 47, 'Fernanda Kunz', 'Joinville', 'SC'),
    (8, 'Sport Life Distribuidora LTDA', 'SportLife', 'sportlife', 48, 'Rafael Mendonca', 'Florianopolis', 'SC'),
    (9, 'Eletro Norde Supply LTDA', 'EletroNorde', 'eletronorde', 81, 'Gustavo Albuquerque', 'Recife', 'PE'),
    (10, 'Moda Prime Confeccoes LTDA', 'ModaPrime', 'modaprime', 85, 'Camila Bezerra', 'Fortaleza', 'CE'),
    (11, 'Pan Am Electronics Import LTDA', 'PanAm Electronics', 'panamelectronics', 21, 'Rodrigo Fontes', 'Rio de Janeiro', 'RJ'),
    (12, 'Verde Campo Utilidades LTDA', 'VerdeCampo', 'verdecampo', 31, 'Adriano Gontijo', 'Belo Horizonte', 'MG')
) AS v(id, legal_name, trade_name, slug, area_code, contact_name, city, state);

INSERT INTO treated.customers (tax_id, first_name, last_name, email, phone, birth_date, segment, city, state, country, created_at)
WITH first_names AS (
    SELECT ARRAY[
        'Ana', 'Bruno', 'Carla', 'Diego', 'Elisa', 'Felipe', 'Gabriela', 'Henrique',
        'Isabela', 'Joao', 'Karina', 'Lucas', 'Mariana', 'Nicolas', 'Olivia', 'Pedro',
        'Queila', 'Rafael', 'Sofia', 'Thiago', 'Ursula', 'Vitor', 'Wanda', 'Yara',
        'Alice', 'Bernardo', 'Camila', 'Daniel', 'Elena', 'Fernando', 'Giovana', 'Hugo',
        'Iris', 'Julia', 'Kevin', 'Larissa', 'Marcelo', 'Natalia', 'Otavio', 'Paula'
    ] AS arr
),
last_names AS (
    SELECT ARRAY[
        'Silva', 'Santos', 'Oliveira', 'Souza', 'Rodrigues', 'Ferreira', 'Alves', 'Pereira',
        'Lima', 'Gomes', 'Costa', 'Ribeiro', 'Martins', 'Carvalho', 'Almeida', 'Lopes',
        'Soares', 'Fernandes', 'Vieira', 'Barbosa', 'Rocha', 'Dias', 'Nascimento', 'Andrade',
        'Moreira', 'Nunes', 'Marques', 'Machado', 'Mendes', 'Freitas', 'Cardoso', 'Ramos',
        'Goncalves', 'Santana', 'Teixeira', 'Correia', 'Cunha', 'Azevedo', 'Monteiro', 'Batista'
    ] AS arr
),
city_names AS (
    SELECT ARRAY[
        'Sao Paulo', 'Rio de Janeiro', 'Belo Horizonte', 'Curitiba', 'Porto Alegre', 'Florianopolis',
        'Salvador', 'Recife', 'Fortaleza', 'Natal', 'Joao Pessoa', 'Maceio', 'Aracaju', 'Goiania',
        'Brasilia', 'Cuiaba', 'Campo Grande', 'Manaus', 'Belem', 'Sao Luis', 'Teresina', 'Vitoria',
        'Campinas', 'Niteroi'
    ] AS arr
),
city_states AS (
    SELECT ARRAY[
        'SP', 'RJ', 'MG', 'PR', 'RS', 'SC',
        'BA', 'PE', 'CE', 'RN', 'PB', 'AL', 'SE', 'GO',
        'DF', 'MT', 'MS', 'AM', 'PA', 'MA', 'PI', 'ES',
        'SP', 'RJ'
    ] AS arr
)
SELECT
    lpad(((g * 104729) % 999999999)::text, 9, '0') || lpad(((g * 791) % 97)::text, 2, '0'),
    fn.arr[(g % 40) + 1],
    ln.arr[((g * 13) % 40) + 1],
    lower(fn.arr[(g % 40) + 1] || '.' || ln.arr[((g * 13) % 40) + 1] || g || '@example.com'),
    '+55 (' || lpad((11 + (g * 13) % 78)::text, 2, '0') || ') 9' || lpad(((g * 3571) % 90000000 + 10000000)::text, 8, '0'),
    DATE '1958-01-01' + (g * 977) % 17000,
    CASE
        WHEN g % 20 = 0 THEN 'Wholesale'
        WHEN g % 5 = 0 THEN 'Premium'
        ELSE 'Retail'
    END,
    cn.arr[((g * 11) % 24) + 1],
    cs.arr[((g * 11) % 24) + 1],
    'Brazil',
    TIMESTAMP '2021-01-01' + make_interval(days => (g * 617) % 1800)
FROM generate_series(1, 160) AS g
CROSS JOIN first_names fn
CROSS JOIN last_names ln
CROSS JOIN city_names cn
CROSS JOIN city_states cs;

INSERT INTO treated.sellers (first_name, last_name, email, phone, hire_date, region, is_active)
WITH seller_first AS (
    SELECT ARRAY[
        'Alexandre', 'Beatriz', 'Caio', 'Deborah', 'Eduardo', 'Fabiana', 'Guilherme',
        'Helena', 'Igor', 'Janaina', 'Kleber', 'Luana', 'Murilo', 'Norma', 'Osvaldo'
    ] AS arr
),
seller_last AS (
    SELECT ARRAY[
        'Prates', 'Duarte', 'Estevam', 'Faria', 'Galvao', 'Horta', 'Ivo',
        'Jesus', 'Lemos', 'Meireles', 'Neves', 'Oliveira', 'Peixoto', 'Quintela', 'Rezende'
    ] AS arr
)
SELECT
    sf.arr[g],
    sl.arr[g],
    lower(sf.arr[g] || '.' || sl.arr[g] || g || '@vendora.com.br'),
    '+55 (' || lpad((11 + (g * 17) % 78)::text, 2, '0') || ') 9' || lpad(((g * 7717) % 90000000 + 20000000)::text, 8, '0'),
    DATE '2015-03-01' + (g * 457) % 3800,
    CASE (g % 5)
        WHEN 0 THEN 'North'
        WHEN 1 THEN 'Northeast'
        WHEN 2 THEN 'Center-West'
        WHEN 3 THEN 'Southeast'
        ELSE 'South'
    END,
    TRUE
FROM generate_series(1, 15) AS g
CROSS JOIN seller_first sf
CROSS JOIN seller_last sl;

INSERT INTO treated.products (id, sku, name, description, category_id, provider_id, cost, price, is_active)
WITH product_names AS (
    SELECT * FROM (VALUES
        (1, 'NovaSound Pulse Bluetooth Headphones'),
        (2, 'UrbanTread Running Shoes'),
        (3, 'IronMax Cordless Drill 18V'),
        (4, 'BrickWorld Space Station Set'),
        (5, 'BrewMaster Espresso Machine'),
        (6, 'FlexFit Yoga Mat 6mm'),
        (7, 'Voltcore X200 Smartphone'),
        (8, 'CottonCore Basic T-Shirt'),
        (9, 'TorquePro Socket Set 150pc'),
        (10, 'PlushPal Teddy Bear XL'),
        (11, 'ChefSteel Knife Set 5pc'),
        (12, 'IronGrip Dumbbell Pair 10kg'),
        (13, 'Zenith 4K Smart TV 55'),
        (14, 'Denimo Slim Fit Jeans'),
        (15, 'IronMax Angle Grinder 750W'),
        (16, 'RacerX RC Car 112 Scale'),
        (17, 'CrispAir Fryer 5L'),
        (18, 'PeakTrail Hiking Backpack 30L'),
        (19, 'AeroBook Air Laptop 14'),
        (20, 'Northpeak Rain Jacket'),
        (21, 'HandyWorks Screwdriver Kit 12pc'),
        (22, 'PuzzleMind Jigsaw 1000 Pieces'),
        (23, 'NonstickPro Frying Pan Set 3pc'),
        (24, 'SwiftStride Soccer Ball Pro'),
        (25, 'Pixelia Snap Digital Camera'),
        (26, 'Silkwave Casual Linen Shirt'),
        (27, 'TorquePro Torque Wrench 12in'),
        (28, 'BrickWorld Medieval Castle Kit'),
        (29, 'ChillBox Blender 1200W'),
        (30, 'SwiftStride Basketball Indoor'),
        (31, 'SonicWave Buds Pro Earbuds'),
        (32, 'UrbanTread Canvas Sneakers'),
        (33, 'IronMax Circular Saw 1400W'),
        (34, 'PlayDome Board Game Quest'),
        (35, 'ChefSteel Chef Knife 8in'),
        (36, 'AquaFlow Swimming Goggles'),
        (37, 'Voltcore Tab S10 Tablet'),
        (38, 'Denimo Cargo Pants'),
        (39, 'HandyWorks Tape Measure 8m'),
        (40, 'RacerX RC Truck Off-Road'),
        (41, 'PureSip Water Filter Jug 3.5L'),
        (42, 'IronGrip Kettlebell 16kg'),
        (43, 'NovaSound Boom Party Speaker'),
        (44, 'Northpeak Waterproof Trek Boots'),
        (45, 'Timberline Jigsaw 650W'),
        (46, 'BrightStart Building Blocks 200pc'),
        (47, 'CrispAir Toaster Oven Deluxe'),
        (48, 'FlexFit Resistance Bands Set'),
        (49, 'Zenith UltraWide Monitor 29'),
        (50, 'Silkwave Classic Polo Shirt'),
        (51, 'TorquePro Impact Driver 20V'),
        (52, 'PlushPal Bunny Soft Toy'),
        (53, 'CozyNest Bed Sheet Set Queen'),
        (54, 'PeakTrail Insulated Bottle 1L'),
        (55, 'Helios Fit GPS Smartwatch'),
        (56, 'CottonCore Fleece Hoodie'),
        (57, 'IronMax Orbital Sander 450W'),
        (58, 'PuzzleMind 3D Puzzle Eiffel Tower'),
        (59, 'ChillBox Food Processor 900W'),
        (60, 'CycleOn Bike Helmet Aero'),
        (61, 'AeroBook Pro Laptop 16'),
        (62, 'AtelierCraft Leather Belt'),
        (63, 'Timberline Router 1200W'),
        (64, 'BrightStart Wooden Train Set'),
        (65, 'NonstickPro Baking Tray Set'),
        (66, 'IronGrip Lifting Belt Pro'),
        (67, 'Pixelia Action Cam 4K'),
        (68, 'Northpeak Merino Wool Beanie'),
        (69, 'TorquePro Rolling Tool Box'),
        (70, 'PlayDome Card Game Duell'),
        (71, 'CozyNest Scented Candle Trio'),
        (72, 'SwiftStride Tennis Racket Pro'),
        (73, 'SonicWave Soundbar System 21'),
        (74, 'CottonCore Flannel Pajama Set'),
        (75, 'IronMax Inverter Welder 200A'),
        (76, 'WonderLab Volcano Science Kit'),
        (77, 'PureSip Electric Kettle Steel'),
        (78, 'FlexFit High Density Foam Roller'),
        (79, 'Voltcore Power Bank 20000mAh'),
        (80, 'Silkwave Evening Dress Line'),
        (81, 'HandyWorks Utility Knife Pro'),
        (82, 'BrickWorld City Fire Station'),
        (83, 'BrewMaster Milk Frother Steel'),
        (84, 'PeakTrail Camping Tent 4P'),
        (85, 'Helios Wireless Charging Pad'),
        (86, 'Denimo Bomber Jacket Urban'),
        (87, 'Timberline Cross Line Laser 30m'),
        (88, 'RacerX Slot Car Racing Circuit'),
        (89, 'ChillBox Stand Mixer 1000W'),
        (90, 'AquaFlow Swim Kickboard Junior'),
        (91, 'Zenith Gaming Console Z1'),
        (92, 'UrbanTread Sport Shorts Dry'),
        (93, 'IronMax Bench Vise 5in'),
        (94, 'PlushPal Dinosaur Family Set'),
        (95, 'CozyNest Weighted Blanket 9kg'),
        (96, 'CycleOn USB Bike Light Set')
    ) AS t(id, name)
),
price_ranges AS (
    SELECT * FROM (VALUES
        (1, 129, 1871),
        (2, 19, 181),
        (3, 39, 761),
        (4, 14, 236),
        (5, 29, 471),
        (6, 24, 376)
    ) AS r(category_id, price_min, price_span)
)
SELECT
    p.id,
    upper(substr(replace(c.name, ' ', ''), 1, 3)) || '-' || lpad(p.id::text, 4, '0'),
    p.name,
    'Simulated ' || lower(c.name) || ' product distributed by ' || prov.trade_name,
    c.id,
    prov.id,
    round((r.price_min + ((p.id * 7919) % r.price_span) + ((p.id * 104729) % 100)::numeric / 100) * (0.58 + ((p.id * 31) % 22) / 100.0), 2),
    round(r.price_min + ((p.id * 7919) % r.price_span) + ((p.id * 104729) % 100)::numeric / 100, 2),
    TRUE
FROM product_names p
JOIN treated.categories c ON c.id = ((p.id - 1) % 6) + 1
JOIN price_ranges r ON r.category_id = c.id
JOIN treated.providers prov ON prov.id = ((p.id - 1) % 12) + 1;

CREATE INDEX idx_orders_customer_id ON treated.orders (customer_id);
CREATE INDEX idx_orders_seller_id ON treated.orders (seller_id);
CREATE INDEX idx_orders_ordered_at ON treated.orders (ordered_at);
CREATE INDEX idx_order_items_product_id ON treated.order_items (product_id);
CREATE INDEX idx_products_category_id ON treated.products (category_id);
CREATE INDEX idx_products_provider_id ON treated.products (provider_id);
CREATE INDEX idx_customers_segment ON treated.customers (segment);
CREATE INDEX idx_customers_city ON treated.customers (city);

CREATE VIEW treated.vw_sales_flat AS
SELECT
    o.id AS order_id,
    o.ordered_at,
    o.status,
    cu.first_name || ' ' || cu.last_name AS customer_name,
    cu.segment AS customer_segment,
    cu.city AS customer_city,
    se.first_name || ' ' || se.last_name AS seller_name,
    se.region AS seller_region,
    cat.name AS category,
    pr.name AS product,
    pr.sku,
    prov.trade_name AS provider,
    oi.quantity,
    oi.unit_price,
    oi.revenue,
    pay.method AS payment_method,
    pay.installments,
    o.shipping_fee,
    o.total_amount
FROM treated.orders o
JOIN treated.customers cu ON cu.id = o.customer_id
JOIN treated.sellers se ON se.id = o.seller_id
JOIN treated.order_items oi ON oi.order_id = o.id
JOIN treated.products pr ON pr.id = oi.product_id
JOIN treated.categories cat ON cat.id = pr.category_id
JOIN treated.providers prov ON prov.id = pr.provider_id
LEFT JOIN treated.payments pay ON pay.order_id = o.id;
