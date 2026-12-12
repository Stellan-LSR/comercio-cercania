CREATE TABLE IF NOT EXISTS comercios (
    id SERIAL PRIMARY KEY,
    nombre VARCHAR(120) NOT NULL,
    rubro VARCHAR(80) NOT NULL,
    distancia_min INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS ofertas (
    id SERIAL PRIMARY KEY,
    comercio_id INTEGER NOT NULL REFERENCES comercios(id) ON DELETE CASCADE,
    titulo VARCHAR(160) NOT NULL,
    etiqueta_promo VARCHAR(60) NOT NULL,
    precio_original NUMERIC(10, 2),
    precio_promo NUMERIC(10, 2),
    es_corta_duracion BOOLEAN NOT NULL DEFAULT FALSE,
    stock_disponible INTEGER NOT NULL DEFAULT 1,
    vistas INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS reservas (
    id SERIAL PRIMARY KEY,
    oferta_id INTEGER NOT NULL REFERENCES ofertas(id) ON DELETE CASCADE,
    codigo_qr VARCHAR(32) UNIQUE NOT NULL,
    estado VARCHAR(20) NOT NULL DEFAULT 'RESERVADO',
    creada_en TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    vence_en TIMESTAMP NOT NULL DEFAULT (CURRENT_TIMESTAMP + INTERVAL '24 hours'),
    canjeada_en TIMESTAMP
);

INSERT INTO comercios (nombre, rubro, distancia_min)
SELECT 'Almacén Don José', 'Almacén y Bebidas', 5
WHERE NOT EXISTS (SELECT 1 FROM comercios);

INSERT INTO comercios (nombre, rubro, distancia_min)
SELECT 'Panadería La Espiga', 'Panadería', 8
WHERE (SELECT COUNT(*) FROM comercios) = 1;

INSERT INTO comercios (nombre, rubro, distancia_min)
SELECT 'Fiambrería El Buen Gusto', 'Fiambrería y Quesos', 12
WHERE (SELECT COUNT(*) FROM comercios) = 2;

INSERT INTO ofertas (comercio_id, titulo, etiqueta_promo, precio_original, precio_promo, es_corta_duracion, stock_disponible, vistas)
SELECT 1, 'Pack 2 Gaseosas Cola 1.5L', '2x1', 4500, 2250, FALSE, 12, 9
WHERE NOT EXISTS (SELECT 1 FROM ofertas);

INSERT INTO ofertas (comercio_id, titulo, etiqueta_promo, precio_original, precio_promo, es_corta_duracion, stock_disponible, vistas)
SELECT 2, 'Docena de Facturas Surtidas + 1/2 kg Pan', '25% OFF', 8000, 6000, TRUE, 8, 14
WHERE (SELECT COUNT(*) FROM ofertas) = 1;

INSERT INTO ofertas (comercio_id, titulo, etiqueta_promo, precio_original, precio_promo, es_corta_duracion, stock_disponible, vistas)
SELECT 3, 'Picada Clásica para 2 Personas', '20% OFF', 12000, 9600, FALSE, 6, 6
WHERE (SELECT COUNT(*) FROM ofertas) = 2;