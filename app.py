import os
import uuid
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for, flash, jsonify, session
import psycopg2
from psycopg2.extras import RealDictCursor

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-key-vitrina")

DB_CONFIG = {
    "host": os.environ.get("DB_HOST", "localhost"),
    "port": os.environ.get("DB_PORT", "5432"),
    "dbname": os.environ.get("DB_NAME", "vitrina_db"),
    "user": os.environ.get("DB_USER", "lucasrocha"),
    "password": os.environ.get("DB_PASSWORD", ""),
}


def get_db_connection():
    database_url = os.environ.get("DATABASE_URL")
    if database_url:
        if database_url.startswith("postgres://"):
            database_url = database_url.replace("postgres://", "postgresql://", 1)
        return psycopg2.connect(database_url, cursor_factory=RealDictCursor)
    return psycopg2.connect(**DB_CONFIG, cursor_factory=RealDictCursor)

def init_db():
    schema_path = os.path.join(os.path.dirname(__file__), "schema.sql")
    if not os.path.exists(schema_path):
        return
    conn = get_db_connection()
    cur = conn.cursor()
    with open(schema_path, "r", encoding="utf-8") as f:
        cur.execute(f.read())
    conn.commit()
    cur.close()
    conn.close()


init_db()

@app.route("/")
def index():
    max_min = request.args.get("max_min", type=int)
    solo_cortas = request.args.get("cortas") == "1"

    conn = get_db_connection()
    cur = conn.cursor()

    query = """
        SELECT o.*, c.nombre AS comercio_nombre, c.rubro, c.distancia_min
        FROM ofertas o
        JOIN comercios c ON o.comercio_id = c.id
        WHERE o.stock_disponible > 0
    """
    params = []

    if max_min is not None:
        query += " AND c.distancia_min <= %s"
        params.append(max_min)

    if solo_cortas:
        query += " AND o.es_corta_duracion = TRUE"

    query += " ORDER BY c.distancia_min ASC, o.id DESC"

    cur.execute(query, params)
    ofertas = cur.fetchall()

    codigos_sesion = session.get("mis_cupones", [])
    mis_cupones = []
    if codigos_sesion:
        cur.execute(
            """
            SELECT r.codigo_qr, r.vence_en, o.titulo, o.etiqueta_promo, o.precio_promo, c.nombre AS comercio_nombre
            FROM reservas r
            JOIN ofertas o ON r.oferta_id = o.id
            JOIN comercios c ON o.comercio_id = c.id
            WHERE r.codigo_qr = ANY(%s)
              AND r.estado = 'RESERVADO'
              AND r.vence_en > CURRENT_TIMESTAMP
            ORDER BY r.id DESC
            """,
            (codigos_sesion,),
        )
        mis_cupones = cur.fetchall()

        # Mantener en sesión solo los cupones que siguen vigentes y reservados
        activos_set = {row["codigo_qr"] for row in mis_cupones}
        session["mis_cupones"] = [cod for cod in codigos_sesion if cod in activos_set]

    cur.close()
    conn.close()

    return render_template(
        "index.html",
        ofertas=ofertas,
        max_min=max_min,
        solo_cortas=solo_cortas,
        mis_cupones=mis_cupones,
    )

@app.route("/ver/<int:oferta_id>", methods=["POST"])
def registrar_vista(oferta_id):
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute(
        "UPDATE ofertas SET vistas = vistas + 1 WHERE id = %s RETURNING vistas",
        (oferta_id,),
    )
    row = cur.fetchone()
    conn.commit()
    cur.close()
    conn.close()

    if not row:
        return jsonify({"ok": False}), 404
    return jsonify({"ok": True, "vistas": row["vistas"]})


@app.route("/reservar/<int:oferta_id>", methods=["POST"])
def reservar(oferta_id):
    conn = get_db_connection()
    cur = conn.cursor()

    cur.execute("SELECT titulo, stock_disponible FROM ofertas WHERE id = %s", (oferta_id,))
    oferta = cur.fetchone()

    if not oferta or oferta["stock_disponible"] <= 0:
        flash("Lo sentimos, esa oferta ya se quedó sin stock.", "warning")
        cur.close()
        conn.close()
        return redirect(url_for("index"))

    codigos_sesion = session.get("mis_cupones", [])
    if codigos_sesion:
        cur.execute(
            """
            SELECT codigo_qr FROM reservas
            WHERE oferta_id = %s
              AND codigo_qr = ANY(%s)
              AND estado = 'RESERVADO'
              AND vence_en > CURRENT_TIMESTAMP
            LIMIT 1
            """,
            (oferta_id, codigos_sesion),
        )
        reserva_existente = cur.fetchone()
        if reserva_existente:
            flash(
                f"Ya tenés un cupón activo para «{oferta['titulo']}» ({reserva_existente['codigo_qr']}). Mostralo en el mostrador antes de pedir otro.",
                "warning",
            )
            cur.close()
            conn.close()
            return redirect(url_for("index"))

    codigo_qr = f"CUP-{uuid.uuid4().hex[:8].upper()}"

    cur.execute(
        "UPDATE ofertas SET stock_disponible = stock_disponible - 1, vistas = vistas + 1 WHERE id = %s",
        (oferta_id,),
    )
    cur.execute(
        "INSERT INTO reservas (oferta_id, codigo_qr) VALUES (%s, %s) RETURNING codigo_qr, vence_en",
        (oferta_id, codigo_qr),
    )
    reserva = cur.fetchone()
    conn.commit()
    cur.close()
    conn.close()

    cupones = session.get("mis_cupones", [])
    cupones.insert(0, reserva["codigo_qr"])
    session["mis_cupones"] = cupones[:10]

    flash(
        f"¡Reserva lista! Tu cupón {reserva['codigo_qr']} para «{oferta['titulo']}» vence en 24 horas.",
        "success",
    )
    return redirect(url_for("index"))


@app.route("/comerciante", methods=["GET", "POST"])
def comerciante():
    conn = get_db_connection()
    cur = conn.cursor()

    if request.method == "POST":
        accion = request.form.get("accion")

        if accion == "crear_comercio":
            nombre = request.form["nombre_comercio"].strip()
            rubro = request.form["rubro_comercio"].strip()
            distancia = int(request.form["distancia_min"])

            cur.execute(
                """
                INSERT INTO comercios (nombre, rubro, distancia_min)
                VALUES (%s, %s, %s)
                """,
                (nombre, rubro, distancia),
            )
            conn.commit()
            flash(f"Comercio «{nombre}» sumado al barrio correctamente.", "success")

        elif accion == "publicar":
            comercio_id = int(request.form["comercio_id"])
            titulo = request.form["titulo"].strip()
            etiqueta = request.form["etiqueta_promo"].strip()
            stock = int(request.form["stock_disponible"])
            es_corta = request.form.get("es_corta_duracion") == "on"

            raw_orig = request.form.get("precio_original", "").strip()
            raw_promo = request.form.get("precio_promo", "").strip()
            precio_original = float(raw_orig) if raw_orig else None
            precio_promo = float(raw_promo) if raw_promo else None

            if precio_original is not None and precio_promo is not None and precio_promo > precio_original:
                flash(
                    "Revisá los montos: el precio de oferta es mayor que el precio anterior.",
                    "warning",
                )

            cur.execute(
                """
                INSERT INTO ofertas (
                    comercio_id, titulo, etiqueta_promo, precio_original,
                    precio_promo, es_corta_duracion, stock_disponible
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (comercio_id, titulo, etiqueta, precio_original, precio_promo, es_corta, stock),
            )
            conn.commit()
            flash(f"Oferta «{titulo}» publicada en la vitrina.", "success")

        elif accion == "canjear":
            codigo = request.form["codigo_qr"].strip().upper()
            cur.execute("SELECT * FROM reservas WHERE codigo_qr = %s", (codigo,))
            reserva = cur.fetchone()

            if not reserva:
                flash(f"Código no válido: «{codigo}» no existe en el sistema.", "danger")
            elif reserva["estado"] == "CANJEADO":
                flash(f"Este cupón ({codigo}) ya fue canjeado anteriormente.", "warning")
            elif reserva["estado"] != "RESERVADO":
                flash(f"Este cupón ({codigo}) no está disponible (estado: {reserva['estado']}).", "warning")
            elif datetime.now() > reserva["vence_en"]:
                cur.execute("UPDATE reservas SET estado = 'VENCIDO' WHERE id = %s", (reserva["id"],))
                conn.commit()
                flash(f"El cupón {codigo} ya venció (superó las 24 horas de vigencia).", "warning")
            else:
                cur.execute(
                    "UPDATE reservas SET estado = 'CANJEADO', canjeada_en = %s WHERE id = %s",
                    (datetime.now(), reserva["id"]),
                )
                conn.commit()
                flash(f"¡Canje realizado con éxito! Cupón {codigo} validado en mostrador.", "success")

    cur.execute("SELECT * FROM comercios ORDER BY id DESC")
    comercios = cur.fetchall()

    cur.execute(
        """
        SELECT o.*, c.nombre AS comercio_nombre,
               COUNT(r.id) FILTER (WHERE r.estado = 'RESERVADO') AS reservas_activas,
               COUNT(r.id) FILTER (WHERE r.estado = 'CANJEADO') AS canjes
        FROM ofertas o
        JOIN comercios c ON o.comercio_id = c.id
        LEFT JOIN reservas r ON r.oferta_id = o.id
        GROUP BY o.id, c.nombre
        ORDER BY o.id DESC
        """
    )
    ofertas = cur.fetchall()

    resumen = {
        "total_vistas": sum(o["vistas"] for o in ofertas),
        "total_reservados": sum(o["reservas_activas"] for o in ofertas),
        "total_canjes": sum(o["canjes"] for o in ofertas),
    }

    cur.close()
    conn.close()
    return render_template(
        "comerciante.html",
        comercios=comercios,
        ofertas=ofertas,
        resumen=resumen,
    )

if __name__ == "__main__":
    app.run(debug=True)