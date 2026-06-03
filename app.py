
from flask import Flask, render_template, request, jsonify
import sqlite3
import csv
import io
import re
from datetime import datetime
from pathlib import Path
from openpyxl import load_workbook

app = Flask(__name__)

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "proyectos.db"


def get_db():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con


def init_db():
    con = get_db()
    cur = con.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS proyectos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nombre TEXT NOT NULL,
        cliente TEXT,
        ruc TEXT,
        comercial TEXT,
        numero_op TEXT,
        tipo_cliente TEXT,
        tipo_proyecto TEXT,
        moneda TEXT DEFAULT 'USD',
        costo_estimado REAL DEFAULT 0,
        precio_sin_igv REAL DEFAULT 0,
        costo_total REAL DEFAULT 0,
        fecha_asignacion TEXT,
        contacto TEXT,
        descripcion TEXT,
        avance REAL DEFAULT 0,
        fecha_cierre TEXT,
        factura TEXT DEFAULT 'Pendiente',
        created_at TEXT
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS cronogramas (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        proyecto_id INTEGER NOT NULL,
        nombre TEXT NOT NULL,
        descripcion TEXT,
        fecha_cierre TEXT,
        avance REAL DEFAULT 0,
        created_at TEXT,
        FOREIGN KEY(proyecto_id) REFERENCES proyectos(id)
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS actividades (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        cronograma_id INTEGER NOT NULL,
        proyecto_id INTEGER NOT NULL,
        item TEXT,
        orden INTEGER DEFAULT 0,
        actividad TEXT NOT NULL,
        responsable TEXT,
        fecha_inicio TEXT,
        fecha_fin TEXT,
        avance REAL DEFAULT 0,
        dependencias TEXT,
        nivel INTEGER DEFAULT 0,
        es_resumen INTEGER DEFAULT 0,
        FOREIGN KEY(cronograma_id) REFERENCES cronogramas(id),
        FOREIGN KEY(proyecto_id) REFERENCES proyectos(id)
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS documentos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        proyecto_id INTEGER NOT NULL,
        nombre TEXT NOT NULL,
        categoria TEXT,
        etapa TEXT,
        enlace_onedrive TEXT NOT NULL,
        descripcion TEXT,
        fecha TEXT,
        usuario TEXT,
        created_at TEXT,
        FOREIGN KEY(proyecto_id) REFERENCES proyectos(id)
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS presupuestos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        proyecto_id INTEGER NOT NULL,
        nombre TEXT NOT NULL,
        descripcion TEXT,
        moneda TEXT DEFAULT 'USD',
        estado TEXT DEFAULT 'activo',
        created_at TEXT,
        FOREIGN KEY(proyecto_id) REFERENCES proyectos(id)
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS presupuesto_partidas (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        presupuesto_id INTEGER NOT NULL,
        proyecto_id INTEGER NOT NULL,
        item TEXT,
        orden INTEGER DEFAULT 0,
        categoria TEXT,
        partida TEXT,
        descripcion TEXT,
        proveedor TEXT,
        oc TEXT,
        cantidad REAL DEFAULT 1,
        costo_estimado REAL DEFAULT 0,
        costo_real REAL DEFAULT 0,
        moneda TEXT DEFAULT 'USD',
        fecha TEXT,
        estado TEXT DEFAULT 'presupuestado',
        created_at TEXT,
        FOREIGN KEY(presupuesto_id) REFERENCES presupuestos(id),
        FOREIGN KEY(proyecto_id) REFERENCES proyectos(id)
    )
    """)


    try:
        cur.execute("ALTER TABLE proyectos ADD COLUMN tipo_proyecto TEXT")
    except Exception:
        pass

    try:
        cur.execute("ALTER TABLE documentos ADD COLUMN etapa TEXT")
    except Exception:
        pass

    con.commit()
    con.close()


def normalizar_header(h):
    return str(h or "").strip().lower().replace("\n", " ").replace("_", " ")


def get_val(row, *aliases):
    keys = {normalizar_header(k): v for k, v in row.items()}
    for a in aliases:
        key = normalizar_header(a)
        if key in keys:
            return keys[key]
    return None


def to_float(v, default=0):
    try:
        if v is None or v == "":
            return default
        s = str(v).strip()
        s = s.replace("S/", "").replace("$", "").replace("USD", "").replace("PEN", "").replace(",", "")
        return float(s)
    except Exception:
        return default


def clean_date(v):
    if not v:
        return ""
    try:
        if hasattr(v, "date"):
            return v.date().isoformat()
    except Exception:
        pass
    return str(v)[:10]


def orden_desde_item(item, fallback=0):
    txt = str(item or "").strip()
    nums = re.findall(r"\d+", txt)
    if not nums:
        return fallback
    try:
        parts = [int(n) for n in nums]
        if len(parts) >= 2:
            return parts[0] * 1000 + parts[1]
        return parts[0] * 1000
    except Exception:
        return fallback


def nivel_desde_item(item):
    txt = str(item or "").strip()
    if not txt:
        return 0
    return max(0, txt.count("."))


def es_tarea_resumen_por_texto(actividad, responsable="", dependencias=""):
    """
    Detecta tareas superiores cuando el Excel no trae nivel de esquema.
    Ejemplos: título principal, INICIO, PLANIFICACIÓN, REQUERIMIENTOS, EJECUCIÓN, CIERRE.
    """
    txt = str(actividad or "").strip()
    if not txt:
        return False

    # Si tiene responsable, normalmente es una subtarea ejecutable.
    if str(responsable or "").strip() not in ["", "-"]:
        return False

    # Si el texto está en mayúsculas y tiene longitud suficiente, se trata como fase/resumen.
    letras = [c for c in txt if c.isalpha()]
    if letras and txt.upper() == txt and len(txt) >= 4:
        return True

    fases = [
        "inicio", "planificación", "planificacion", "requerimientos",
        "ejecución", "ejecucion", "cierre", "implementación",
        "implementacion", "despliegue", "validación", "validacion",
        "entrega", "soporte", "aprovisionamiento"
    ]
    return txt.lower() in fases


def recalcular_avances_cronograma(con, cronograma_id):
    """
    Reglas:
    1. Las subtareas son editables.
    2. Las tareas superiores/resumen se calculan automáticamente.
    3. El primer resumen del cronograma, normalmente Item 1 o título principal,
       calcula el promedio de TODAS las subtareas reales.
    4. Las fases intermedias calculan el promedio de las subtareas de su bloque.
    """
    rows = con.execute("""
        SELECT *
        FROM actividades
        WHERE cronograma_id = ?
        ORDER BY orden ASC, id ASC
    """, (cronograma_id,)).fetchall()

    acts = [dict(r) for r in rows]
    if not acts:
        return 0

    # 1. Detectar tareas resumen.
    for a in acts:
        item = str(a.get("item") or "").strip()
        actividad = str(a.get("actividad") or "")
        responsable = str(a.get("responsable") or "")
        dependencias = str(a.get("dependencias") or "")

        tiene_hijos_por_item = False
        if item:
            tiene_hijos_por_item = any(
                str(h.get("item") or "").startswith(item + ".")
                and str(h.get("item") or "") != item
                for h in acts
            )

        resumen_texto = es_tarea_resumen_por_texto(actividad, responsable, dependencias)
        es_resumen = 1 if (tiene_hijos_por_item or resumen_texto) else 0

        con.execute(
            "UPDATE actividades SET es_resumen = ? WHERE id = ?",
            (es_resumen, a["id"])
        )
        a["es_resumen"] = es_resumen

    # Lista de subtareas reales.
    subtareas = [a for a in acts if int(a.get("es_resumen") or 0) == 0]

    # 2. Calcular cada tarea resumen.
    resumenes = [a for a in acts if int(a.get("es_resumen") or 0) == 1]

    for r_index, r in enumerate(resumenes):
        item = str(r.get("item") or "").strip()
        hijos = []

        # Caso especial: primer resumen / actividad principal.
        # Debe sumar TODAS las subtareas reales del cronograma.
        es_principal = False
        try:
            es_principal = acts.index(r) == 0
        except Exception:
            es_principal = False

        if item in ["1", "1.0", "0"] or es_principal:
            hijos = subtareas

        # Si no es principal, intentar jerarquía por item: 2 -> 2.1, 2.2.
        if not hijos and item:
            hijos = [
                h for h in subtareas
                if str(h.get("item") or "").startswith(item + ".")
                and str(h.get("item") or "") != item
            ]

        # Si no hay jerarquía por item, usar bloque hasta el siguiente resumen.
        if not hijos:
            pos_r = acts.index(r)
            pos_fin = len(acts)

            for j in range(pos_r + 1, len(acts)):
                if int(acts[j].get("es_resumen") or 0) == 1:
                    pos_fin = j
                    break

            hijos = [
                h for h in acts[pos_r + 1:pos_fin]
                if int(h.get("es_resumen") or 0) == 0
            ]

        if hijos:
            promedio = sum(float(h.get("avance") or 0) for h in hijos) / len(hijos)
            con.execute(
                "UPDATE actividades SET avance = ? WHERE id = ?",
                (round(promedio, 2), r["id"])
            )
            r["avance"] = round(promedio, 2)

    # 3. Avance general del cronograma: promedio de todas las subtareas reales.
    row = con.execute("""
        SELECT COALESCE(AVG(avance), 0) AS avance
        FROM actividades
        WHERE cronograma_id = ? AND COALESCE(es_resumen, 0) = 0
    """, (cronograma_id,)).fetchone()

    avance = round(float(row["avance"] or 0), 2)

    cierre = con.execute("""
        SELECT MAX(fecha_fin) AS fecha_cierre
        FROM actividades
        WHERE cronograma_id = ?
    """, (cronograma_id,)).fetchone()["fecha_cierre"]

    proyecto_id = con.execute(
        "SELECT proyecto_id FROM cronogramas WHERE id = ?",
        (cronograma_id,)
    ).fetchone()["proyecto_id"]

    con.execute(
        "UPDATE cronogramas SET avance = ?, fecha_cierre = ? WHERE id = ?",
        (avance, cierre or "", cronograma_id)
    )
    con.execute(
        "UPDATE proyectos SET avance = ?, fecha_cierre = ? WHERE id = ?",
        (avance, cierre or "", proyecto_id)
    )

    return avance


def recalcular_costo_total(con, proyecto_id):
    row = con.execute("""
        SELECT COALESCE(SUM(
            CASE
                WHEN costo_real IS NOT NULL AND costo_real > 0 THEN costo_real
                ELSE costo_estimado
            END
        ), 0) AS total
        FROM presupuesto_partidas
        WHERE proyecto_id = ?
    """, (proyecto_id,)).fetchone()

    total = float(row["total"] or 0)
    con.execute("UPDATE proyectos SET costo_total = ? WHERE id = ?", (total, proyecto_id))
    return total


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/proyectos", methods=["GET"])
def listar_proyectos():
    con = get_db()
    rows = con.execute("SELECT * FROM proyectos ORDER BY id DESC").fetchall()
    con.close()
    return jsonify([dict(r) for r in rows])


@app.route("/api/proyectos", methods=["POST"])
def crear_proyecto():
    data = request.json or {}

    nombre = data.get("nombre") or data.get("proyecto")
    if not nombre:
        return jsonify({"error": "Nombre del proyecto es obligatorio"}), 400

    con = get_db()
    cur = con.cursor()
    cur.execute("""
        INSERT INTO proyectos (
            nombre, cliente, ruc, comercial, numero_op, tipo_cliente, tipo_proyecto, moneda,
            costo_estimado, precio_sin_igv, costo_total, fecha_asignacion,
            contacto, descripcion, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        nombre,
        data.get("cliente", ""),
        data.get("ruc", ""),
        data.get("comercial", ""),
        data.get("numero_op", ""),
        data.get("tipo_cliente", "Privado"),
        data.get("tipo_proyecto", "Proyecto"),
        data.get("moneda", "USD"),
        to_float(data.get("costo_estimado"), 0),
        to_float(data.get("precio_sin_igv"), 0),
        0,
        data.get("fecha_asignacion", ""),
        data.get("contacto", ""),
        data.get("descripcion", ""),
        datetime.now().isoformat(timespec="seconds")
    ))
    proyecto_id = cur.lastrowid
    con.commit()
    con.close()

    return jsonify({"ok": True, "id": proyecto_id}), 201



@app.route("/api/proyectos/<int:proyecto_id>", methods=["GET"])
def obtener_proyecto(proyecto_id):
    con = get_db()
    proyecto = con.execute("SELECT * FROM proyectos WHERE id = ?", (proyecto_id,)).fetchone()
    con.close()

    if not proyecto:
        return jsonify({"error": "Proyecto no encontrado"}), 404

    return jsonify(dict(proyecto))


@app.route("/api/proyectos/<int:proyecto_id>", methods=["PUT"])
def actualizar_proyecto(proyecto_id):
    data = request.json or {}

    con = get_db()
    proyecto = con.execute("SELECT * FROM proyectos WHERE id = ?", (proyecto_id,)).fetchone()

    if not proyecto:
        con.close()
        return jsonify({"error": "Proyecto no encontrado"}), 404

    con.execute("""
        UPDATE proyectos
        SET nombre = ?,
            cliente = ?,
            ruc = ?,
            comercial = ?,
            numero_op = ?,
            tipo_cliente = ?,
            tipo_proyecto = ?,
            moneda = ?,
            costo_estimado = ?,
            precio_sin_igv = ?,
            fecha_asignacion = ?,
            contacto = ?,
            descripcion = ?
        WHERE id = ?
    """, (
        data.get("nombre", proyecto["nombre"]),
        data.get("cliente", proyecto["cliente"]),
        data.get("ruc", proyecto["ruc"]),
        data.get("comercial", proyecto["comercial"]),
        data.get("numero_op", proyecto["numero_op"]),
        data.get("tipo_cliente", proyecto["tipo_cliente"]),
        data.get("tipo_proyecto", proyecto["tipo_proyecto"] if "tipo_proyecto" in proyecto.keys() else "Proyecto"),
        data.get("moneda", proyecto["moneda"]),
        to_float(data.get("costo_estimado", proyecto["costo_estimado"]), 0),
        to_float(data.get("precio_sin_igv", proyecto["precio_sin_igv"]), 0),
        data.get("fecha_asignacion", proyecto["fecha_asignacion"]),
        data.get("contacto", proyecto["contacto"]),
        data.get("descripcion", proyecto["descripcion"]),
        proyecto_id
    ))

    con.commit()
    con.close()

    return jsonify({"ok": True, "id": proyecto_id})

@app.route("/api/proyectos/<int:proyecto_id>", methods=["DELETE"])
def eliminar_proyecto(proyecto_id):
    con = get_db()
    con.execute("DELETE FROM presupuesto_partidas WHERE proyecto_id = ?", (proyecto_id,))
    con.execute("DELETE FROM presupuestos WHERE proyecto_id = ?", (proyecto_id,))
    con.execute("DELETE FROM actividades WHERE proyecto_id = ?", (proyecto_id,))
    con.execute("DELETE FROM cronogramas WHERE proyecto_id = ?", (proyecto_id,))
    con.execute("DELETE FROM proyectos WHERE id = ?", (proyecto_id,))
    con.commit()
    con.close()
    return jsonify({"ok": True})


@app.route("/api/cronogramas", methods=["GET"])
def listar_cronogramas():
    con = get_db()
    rows = con.execute("""
        SELECT c.*, p.numero_op, p.nombre AS proyecto, p.cliente
        FROM cronogramas c
        JOIN proyectos p ON p.id = c.proyecto_id
        ORDER BY c.id DESC
    """).fetchall()
    con.close()
    return jsonify([dict(r) for r in rows])


@app.route("/api/cronogramas", methods=["POST"])
def crear_cronograma():
    data = request.json or {}
    proyecto_id = data.get("proyecto_id")
    nombre = data.get("nombre")

    if not proyecto_id or not nombre:
        return jsonify({"error": "Proyecto y nombre son obligatorios"}), 400

    con = get_db()
    cur = con.cursor()
    cur.execute("""
        INSERT INTO cronogramas (proyecto_id, nombre, descripcion, created_at)
        VALUES (?, ?, ?, ?)
    """, (
        proyecto_id,
        nombre,
        data.get("descripcion", ""),
        datetime.now().isoformat(timespec="seconds")
    ))
    cronograma_id = cur.lastrowid
    con.commit()
    con.close()
    return jsonify({"ok": True, "id": cronograma_id}), 201


@app.route("/api/cronogramas/<int:cronograma_id>", methods=["GET"])
def obtener_cronograma(cronograma_id):
    con = get_db()
    cronograma = con.execute("""
        SELECT c.*, p.numero_op, p.nombre AS proyecto, p.cliente
        FROM cronogramas c
        JOIN proyectos p ON p.id = c.proyecto_id
        WHERE c.id = ?
    """, (cronograma_id,)).fetchone()

    if not cronograma:
        con.close()
        return jsonify({"error": "Cronograma no encontrado"}), 404

    actividades = con.execute("""
        SELECT *
        FROM actividades
        WHERE cronograma_id = ?
        ORDER BY orden ASC, id ASC
    """, (cronograma_id,)).fetchall()

    con.close()
    return jsonify({
        "cronograma": dict(cronograma),
        "actividades": [dict(a) for a in actividades]
    })


@app.route("/api/cronogramas/<int:cronograma_id>", methods=["DELETE"])
def eliminar_cronograma(cronograma_id):
    con = get_db()
    cronograma = con.execute("SELECT * FROM cronogramas WHERE id = ?", (cronograma_id,)).fetchone()
    if not cronograma:
        con.close()
        return jsonify({"error": "Cronograma no encontrado"}), 404

    proyecto_id = cronograma["proyecto_id"]
    con.execute("DELETE FROM actividades WHERE cronograma_id = ?", (cronograma_id,))
    con.execute("DELETE FROM cronogramas WHERE id = ?", (cronograma_id,))
    con.execute("UPDATE proyectos SET avance = 0, fecha_cierre = '' WHERE id = ?", (proyecto_id,))
    con.commit()
    con.close()
    return jsonify({"ok": True})


@app.route("/api/cronogramas/<int:cronograma_id>/import", methods=["POST"])
def importar_cronograma(cronograma_id):
    if "file" not in request.files:
        return jsonify({"error": "No se envió archivo"}), 400

    file = request.files["file"]
    filename = (file.filename or "").lower()

    if not filename.endswith((".xlsx", ".csv")):
        return jsonify({"error": "Formato no soportado. Usa .xlsx o .csv"}), 400

    con = get_db()
    cronograma = con.execute("SELECT * FROM cronogramas WHERE id = ?", (cronograma_id,)).fetchone()
    if not cronograma:
        con.close()
        return jsonify({"error": "Cronograma no encontrado"}), 404

    proyecto_id = cronograma["proyecto_id"]

    # Limpia actividades anteriores para evitar duplicados al reimportar.
    con.execute("DELETE FROM actividades WHERE cronograma_id = ?", (cronograma_id,))

    actividades = []

    def parse_row(row, idx):
        item = get_val(row, "Item", "ID", "Orden", "Código", "Codigo", "#") or str(idx)
        actividad = get_val(row, "Actividad", "Tarea", "Nombre", "Descripción", "Descripcion", "Task Name")
        if not actividad:
            return None

        responsable = get_val(row, "Responsable", "Asignado a", "Owner", "Recurso") or ""
        inicio = clean_date(get_val(row, "Fecha Inicio", "Inicio", "Start", "Comienzo"))
        fin = clean_date(get_val(row, "Fecha Fin", "Fin", "Finish", "Término", "Termino"))
        avance = to_float(get_val(row, "Avance", "% Avance", "% Completado", "Porcentaje"), 0)
        dependencias = get_val(row, "Dependencias", "Predecesoras", "Predecessors", "Predecesor") or ""
        nivel = int(to_float(get_val(row, "Nivel", "Outline Level", "Nivel de esquema"), nivel_desde_item(item)))

        return {
            "item": str(item),
            "orden": orden_desde_item(item, idx),
            "actividad": str(actividad),
            "responsable": str(responsable),
            "fecha_inicio": inicio,
            "fecha_fin": fin,
            "avance": max(0, min(100, avance)),
            "dependencias": str(dependencias),
            "nivel": nivel,
            "es_resumen": 1 if es_tarea_resumen_por_texto(actividad, responsable, dependencias) else 0
        }

    try:
        if filename.endswith(".xlsx"):
            wb = load_workbook(file, data_only=True)
            for ws in wb.worksheets:
                header_row = None
                headers = []

                for i, values in enumerate(ws.iter_rows(min_row=1, max_row=min(30, ws.max_row), values_only=True), start=1):
                    joined = " ".join([normalizar_header(v) for v in values])
                    score = sum(1 for token in ["actividad", "tarea", "fecha", "inicio", "fin", "avance", "responsable"] if token in joined)
                    if score >= 2:
                        header_row = i
                        headers = [str(v).strip() if v is not None else "" for v in values]
                        break

                if not header_row:
                    continue

                for idx, values in enumerate(ws.iter_rows(min_row=header_row + 1, values_only=True), start=1):
                    row = dict(zip(headers, values))
                    item = parse_row(row, idx)
                    if item:
                        actividades.append(item)

        else:
            content = file.read().decode("utf-8-sig")
            reader = csv.DictReader(io.StringIO(content))
            for idx, row in enumerate(reader, start=1):
                item = parse_row(row, idx)
                if item:
                    actividades.append(item)

        actividades.sort(key=lambda x: x["orden"])

        cur = con.cursor()
        for a in actividades:
            cur.execute("""
                INSERT INTO actividades (
                    cronograma_id, proyecto_id, item, orden, actividad, responsable,
                    fecha_inicio, fecha_fin, avance, dependencias, nivel, es_resumen
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                cronograma_id,
                proyecto_id,
                a["item"],
                a["orden"],
                a["actividad"],
                a["responsable"],
                a["fecha_inicio"],
                a["fecha_fin"],
                a["avance"],
                a["dependencias"],
                a["nivel"],
                a["es_resumen"]
            ))

        recalcular_avances_cronograma(con, cronograma_id)
        con.commit()
        con.close()

        return jsonify({"ok": True, "actividades_importadas": len(actividades)}), 201

    except Exception as e:
        con.close()
        return jsonify({"error": str(e)}), 500



@app.route("/api/actividades", methods=["POST"])
def crear_actividad_manual():
    data = request.json or {}
    cronograma_id = data.get("cronograma_id")

    if not cronograma_id:
        return jsonify({"error": "Cronograma no indicado"}), 400

    con = get_db()
    cronograma = con.execute("SELECT * FROM cronogramas WHERE id = ?", (cronograma_id,)).fetchone()

    if not cronograma:
        con.close()
        return jsonify({"error": "Cronograma no encontrado"}), 404

    proyecto_id = cronograma["proyecto_id"]
    item = data.get("item", "")
    actividad = data.get("actividad", "Nueva actividad")

    es_resumen = 1 if es_tarea_resumen_por_texto(actividad, data.get("responsable", ""), data.get("dependencias", "")) else 0

    cur = con.cursor()
    cur.execute("""
        INSERT INTO actividades (
            cronograma_id, proyecto_id, item, orden, actividad, responsable,
            fecha_inicio, fecha_fin, avance, dependencias, nivel, es_resumen
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        cronograma_id,
        proyecto_id,
        item,
        orden_desde_item(item, 999999),
        actividad,
        data.get("responsable", ""),
        data.get("fecha_inicio", ""),
        data.get("fecha_fin", ""),
        to_float(data.get("avance"), 0),
        data.get("dependencias", ""),
        int(to_float(data.get("nivel"), nivel_desde_item(item))),
        es_resumen
    ))

    actividad_id = cur.lastrowid
    recalcular_avances_cronograma(con, cronograma_id)
    con.commit()
    con.close()

    return jsonify({"ok": True, "id": actividad_id}), 201


@app.route("/api/actividades/<int:actividad_id>", methods=["PUT"])
def editar_actividad(actividad_id):
    data = request.json or {}

    campos_permitidos = {
        "item", "actividad", "responsable", "fecha_inicio", "fecha_fin",
        "avance", "dependencias", "nivel"
    }

    campo = data.get("campo")
    valor = data.get("valor")

    if campo not in campos_permitidos:
        return jsonify({"error": "Campo no permitido"}), 400

    con = get_db()
    actividad = con.execute("SELECT * FROM actividades WHERE id = ?", (actividad_id,)).fetchone()

    if not actividad:
        con.close()
        return jsonify({"error": "Actividad no encontrada"}), 404

    cronograma_id = actividad["cronograma_id"]

    if campo in {"avance", "nivel"}:
        valor = to_float(valor, 0)
        if campo == "avance":
            valor = max(0, min(100, valor))

    con.execute(f"UPDATE actividades SET {campo} = ? WHERE id = ?", (valor, actividad_id))

    if campo == "item":
        orden = orden_desde_item(valor, actividad["orden"] or 999999)
        nivel = nivel_desde_item(valor)
        con.execute("UPDATE actividades SET orden = ?, nivel = ? WHERE id = ?", (orden, nivel, actividad_id))

    if campo in {"actividad", "responsable", "dependencias", "item", "nivel"}:
        actual = con.execute("SELECT * FROM actividades WHERE id = ?", (actividad_id,)).fetchone()
        es_resumen = 1 if es_tarea_resumen_por_texto(actual["actividad"], actual["responsable"], actual["dependencias"]) else int(actual["es_resumen"] or 0)
        con.execute("UPDATE actividades SET es_resumen = ? WHERE id = ?", (es_resumen, actividad_id))

    recalcular_avances_cronograma(con, cronograma_id)
    con.commit()
    con.close()

    return jsonify({"ok": True, "id": actividad_id})


@app.route("/api/actividades/<int:actividad_id>", methods=["DELETE"])
def eliminar_actividad(actividad_id):
    con = get_db()
    actividad = con.execute("SELECT * FROM actividades WHERE id = ?", (actividad_id,)).fetchone()

    if not actividad:
        con.close()
        return jsonify({"error": "Actividad no encontrada"}), 404

    cronograma_id = actividad["cronograma_id"]

    con.execute("DELETE FROM actividades WHERE id = ?", (actividad_id,))
    recalcular_avances_cronograma(con, cronograma_id)
    con.commit()
    con.close()

    return jsonify({"ok": True, "id": actividad_id})

@app.route("/api/actividades/<int:actividad_id>/avance", methods=["PUT"])
def actualizar_avance_actividad(actividad_id):
    data = request.json or {}
    avance = max(0, min(100, to_float(data.get("avance"), 0)))

    con = get_db()
    actividad = con.execute("SELECT * FROM actividades WHERE id = ?", (actividad_id,)).fetchone()
    if not actividad:
        con.close()
        return jsonify({"error": "Actividad no encontrada"}), 404

    if actividad["es_resumen"]:
        con.close()
        return jsonify({"error": "No se puede editar una actividad resumen"}), 400

    con.execute("UPDATE actividades SET avance = ? WHERE id = ?", (avance, actividad_id))
    recalcular_avances_cronograma(con, actividad["cronograma_id"])
    con.commit()
    con.close()
    return jsonify({"ok": True})


@app.route("/api/presupuestos", methods=["GET"])
def listar_presupuestos():
    con = get_db()
    rows = con.execute("""
        SELECT pr.*, p.numero_op, p.nombre AS proyecto, p.cliente,
               COUNT(pp.id) AS partidas,
               COALESCE(SUM(CASE WHEN pp.costo_real > 0 THEN pp.costo_real ELSE pp.costo_estimado END), 0) AS total
        FROM presupuestos pr
        JOIN proyectos p ON p.id = pr.proyecto_id
        LEFT JOIN presupuesto_partidas pp ON pp.presupuesto_id = pr.id
        GROUP BY pr.id
        ORDER BY pr.id DESC
    """).fetchall()
    con.close()
    return jsonify([dict(r) for r in rows])


@app.route("/api/presupuestos", methods=["POST"])
def crear_presupuesto():
    data = request.json or {}
    proyecto_id = data.get("proyecto_id")
    nombre = data.get("nombre")

    if not proyecto_id or not nombre:
        return jsonify({"error": "Proyecto y nombre son obligatorios"}), 400

    con = get_db()
    proyecto = con.execute("SELECT * FROM proyectos WHERE id = ?", (proyecto_id,)).fetchone()
    if not proyecto:
        con.close()
        return jsonify({"error": "Proyecto no encontrado"}), 404

    cur = con.cursor()
    cur.execute("""
        INSERT INTO presupuestos (proyecto_id, nombre, descripcion, moneda, created_at)
        VALUES (?, ?, ?, ?, ?)
    """, (
        proyecto_id,
        nombre,
        data.get("descripcion", ""),
        data.get("moneda") or proyecto["moneda"] or "USD",
        datetime.now().isoformat(timespec="seconds")
    ))
    presupuesto_id = cur.lastrowid
    con.commit()
    con.close()
    return jsonify({"ok": True, "id": presupuesto_id}), 201


@app.route("/api/presupuestos/<int:presupuesto_id>", methods=["GET"])
def obtener_presupuesto(presupuesto_id):
    con = get_db()
    presupuesto = con.execute("""
        SELECT pr.*, p.numero_op, p.nombre AS proyecto, p.cliente
        FROM presupuestos pr
        JOIN proyectos p ON p.id = pr.proyecto_id
        WHERE pr.id = ?
    """, (presupuesto_id,)).fetchone()

    if not presupuesto:
        con.close()
        return jsonify({"error": "Presupuesto no encontrado"}), 404

    partidas = con.execute("""
        SELECT *
        FROM presupuesto_partidas
        WHERE presupuesto_id = ?
        ORDER BY orden ASC, id ASC
    """, (presupuesto_id,)).fetchall()

    total = sum(float((p["costo_real"] if p["costo_real"] else p["costo_estimado"]) or 0) for p in partidas)

    con.close()
    return jsonify({
        "presupuesto": dict(presupuesto),
        "partidas": [dict(p) for p in partidas],
        "total": total
    })


@app.route("/api/presupuestos/<int:presupuesto_id>", methods=["DELETE"])
def eliminar_presupuesto(presupuesto_id):
    con = get_db()
    presupuesto = con.execute("SELECT * FROM presupuestos WHERE id = ?", (presupuesto_id,)).fetchone()
    if not presupuesto:
        con.close()
        return jsonify({"error": "Presupuesto no encontrado"}), 404

    proyecto_id = presupuesto["proyecto_id"]
    con.execute("DELETE FROM presupuesto_partidas WHERE presupuesto_id = ?", (presupuesto_id,))
    con.execute("DELETE FROM presupuestos WHERE id = ?", (presupuesto_id,))
    recalcular_costo_total(con, proyecto_id)
    con.commit()
    con.close()
    return jsonify({"ok": True})


@app.route("/api/presupuestos/<int:presupuesto_id>/import", methods=["POST"])
def importar_presupuesto(presupuesto_id):
    if "file" not in request.files:
        return jsonify({"error": "No se envió archivo"}), 400

    file = request.files["file"]
    filename = (file.filename or "").lower()

    if not filename.endswith((".xlsx", ".csv")):
        return jsonify({"error": "Formato no soportado. Usa .xlsx o .csv"}), 400

    con = get_db()
    presupuesto = con.execute("SELECT * FROM presupuestos WHERE id = ?", (presupuesto_id,)).fetchone()
    if not presupuesto:
        con.close()
        return jsonify({"error": "Presupuesto no encontrado"}), 404

    proyecto_id = presupuesto["proyecto_id"]
    moneda = presupuesto["moneda"] or "USD"

    con.execute("DELETE FROM presupuesto_partidas WHERE presupuesto_id = ?", (presupuesto_id,))

    partidas = []
    metadata = {}

    def es_categoria(item, desc):
        item = str(item or "").strip()
        return item and any(c.isalpha() for c in item) and not str(desc or "").strip()

    def parse_row(row, idx):
        item = get_val(row, "Item", "Ítem", "Orden", "#", "Código", "Codigo", "ID") or str(idx)
        desc = get_val(row, "Descripción de Producto", "Descripcion de Producto", "Descripción", "Descripcion", "Detalle", "Partida", "Concepto", "Producto", "Servicio")

        return item, desc

    try:
        if filename.endswith(".xlsx"):
            wb = load_workbook(file, data_only=True)

            for ws in wb.worksheets:
                for row in ws.iter_rows(min_row=1, max_row=min(12, ws.max_row), values_only=True):
                    vals = list(row)
                    for i, v in enumerate(vals):
                        key = normalizar_header(v)
                        nxt = vals[i + 1] if i + 1 < len(vals) else None
                        if key == "op":
                            metadata["op"] = nxt
                        elif key == "cliente":
                            metadata["cliente"] = nxt
                        elif key in ["moneda", "tipo moneda"]:
                            metadata["moneda"] = nxt

                header_row = None
                headers = []

                for i, values in enumerate(ws.iter_rows(min_row=1, max_row=min(30, ws.max_row), values_only=True), start=1):
                    joined = " ".join([normalizar_header(v) for v in values])
                    score = sum(1 for token in ["item", "descripción", "descripcion", "proveedor", "costo estimado", "costo real", "oc"] if token in joined)
                    if score >= 2:
                        header_row = i
                        headers = [str(v).strip() if v is not None else "" for v in values]
                        break

                if not header_row:
                    continue

                categoria = "General"
                for idx, values in enumerate(ws.iter_rows(min_row=header_row + 1, values_only=True), start=1):
                    row = dict(zip(headers, values))
                    item, desc = parse_row(row, idx)

                    if es_categoria(item, desc):
                        categoria = str(item)
                        continue

                    if not desc:
                        continue

                    cantidad = to_float(get_val(row, "Unidad", "Cantidad", "Qty", "Unidades"), 1)
                    costo_estimado = to_float(get_val(row, "Costo Estimado", "Presupuesto", "Monto Estimado", "Subtotal", "Total"), 0)
                    costo_real = to_float(get_val(row, "Costo Real", "Costo Ejecutado", "Real"), 0)
                    proveedor = get_val(row, "Proveedor", "Empresa", "Vendor") or ""
                    oc = get_val(row, "OC", "Orden de Compra", "Orden Compra", "OrdenCompra") or ""
                    fecha = clean_date(get_val(row, "Fecha", "Date"))

                    partidas.append({
                        "item": str(item),
                        "orden": orden_desde_item(item, idx),
                        "categoria": categoria,
                        "partida": str(item),
                        "descripcion": str(desc),
                        "proveedor": str(proveedor),
                        "oc": str(oc),
                        "cantidad": cantidad,
                        "costo_estimado": costo_estimado,
                        "costo_real": costo_real or costo_estimado,
                        "moneda": metadata.get("moneda") or moneda,
                        "fecha": fecha
                    })

        else:
            content = file.read().decode("utf-8-sig")
            reader = csv.DictReader(io.StringIO(content))
            categoria = "General"

            for idx, row in enumerate(reader, start=1):
                item, desc = parse_row(row, idx)

                if es_categoria(item, desc):
                    categoria = str(item)
                    continue

                if not desc:
                    continue

                costo_estimado = to_float(get_val(row, "Costo Estimado", "Presupuesto", "Monto Estimado", "Subtotal", "Total"), 0)
                costo_real = to_float(get_val(row, "Costo Real", "Costo Ejecutado", "Real"), 0)

                partidas.append({
                    "item": str(item),
                    "orden": orden_desde_item(item, idx),
                    "categoria": categoria,
                    "partida": str(item),
                    "descripcion": str(desc),
                    "proveedor": str(get_val(row, "Proveedor", "Empresa", "Vendor") or ""),
                    "oc": str(get_val(row, "OC", "Orden de Compra", "Orden Compra", "OrdenCompra") or ""),
                    "cantidad": to_float(get_val(row, "Unidad", "Cantidad", "Qty", "Unidades"), 1),
                    "costo_estimado": costo_estimado,
                    "costo_real": costo_real or costo_estimado,
                    "moneda": get_val(row, "Moneda") or moneda,
                    "fecha": clean_date(get_val(row, "Fecha", "Date"))
                })

        partidas.sort(key=lambda p: p["orden"])

        cur = con.cursor()
        for p in partidas:
            cur.execute("""
                INSERT INTO presupuesto_partidas (
                    presupuesto_id, proyecto_id, item, orden, categoria, partida, descripcion,
                    proveedor, oc, cantidad, costo_estimado, costo_real, moneda, fecha, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                presupuesto_id,
                proyecto_id,
                p["item"],
                p["orden"],
                p["categoria"],
                p["partida"],
                p["descripcion"],
                p["proveedor"],
                p["oc"],
                p["cantidad"],
                p["costo_estimado"],
                p["costo_real"],
                p["moneda"],
                p["fecha"],
                datetime.now().isoformat(timespec="seconds")
            ))

        total = recalcular_costo_total(con, proyecto_id)
        con.commit()
        con.close()
        return jsonify({"ok": True, "partidas_importadas": len(partidas), "total": total}), 201

    except Exception as e:
        con.close()
        return jsonify({"error": str(e)}), 500


@app.route("/api/presupuesto_partidas/<int:partida_id>/oc", methods=["PUT"])
def actualizar_oc(partida_id):
    data = request.json or {}
    con = get_db()
    con.execute("UPDATE presupuesto_partidas SET oc = ? WHERE id = ?", (data.get("oc", ""), partida_id))
    con.commit()
    con.close()
    return jsonify({"ok": True})


@app.route("/api/proyectos/<int:proyecto_id>/costos_resumen", methods=["GET"])
def costos_resumen(proyecto_id):
    con = get_db()
    proyecto = con.execute("SELECT * FROM proyectos WHERE id = ?", (proyecto_id,)).fetchone()
    if not proyecto:
        con.close()
        return jsonify({"error": "Proyecto no encontrado"}), 404

    categorias = con.execute("""
        SELECT categoria,
               COUNT(*) AS partidas,
               COALESCE(SUM(costo_estimado), 0) AS costo_estimado,
               COALESCE(SUM(costo_real), 0) AS costo_real
        FROM presupuesto_partidas
        WHERE proyecto_id = ?
        GROUP BY categoria
        ORDER BY categoria ASC
    """, (proyecto_id,)).fetchall()

    partidas = con.execute("""
        SELECT *
        FROM presupuesto_partidas
        WHERE proyecto_id = ?
        ORDER BY orden ASC, id ASC
    """, (proyecto_id,)).fetchall()

    categorias_out = []
    total_est = 0
    total_real = 0

    for c in categorias:
        est = float(c["costo_estimado"] or 0)
        real = float(c["costo_real"] or 0)
        total_est += est
        total_real += real
        categorias_out.append({
            "categoria": c["categoria"],
            "partidas": c["partidas"],
            "costo_estimado": est,
            "costo_real": real,
            "ahorro": est - real
        })

    con.close()
    return jsonify({
        "proyecto": dict(proyecto),
        "categorias": categorias_out,
        "partidas": [dict(p) for p in partidas],
        "totales": {
            "costo_estimado": total_est,
            "costo_real": total_real,
            "ahorro": total_est - total_real
        }
    })



@app.route("/api/documentos", methods=["GET"])
def listar_documentos():
    proyecto_id = request.args.get("proyecto_id")
    con = get_db()

    if proyecto_id:
        rows = con.execute("""
            SELECT d.*, p.numero_op, p.nombre AS proyecto, p.cliente
            FROM documentos d
            JOIN proyectos p ON p.id = d.proyecto_id
            WHERE d.proyecto_id = ?
            ORDER BY d.id DESC
        """, (proyecto_id,)).fetchall()
    else:
        rows = con.execute("""
            SELECT d.*, p.numero_op, p.nombre AS proyecto, p.cliente
            FROM documentos d
            JOIN proyectos p ON p.id = d.proyecto_id
            ORDER BY d.id DESC
        """).fetchall()

    con.close()
    return jsonify([dict(r) for r in rows])


@app.route("/api/documentos", methods=["POST"])
def crear_documento():
    data = request.json or {}

    proyecto_id = data.get("proyecto_id")
    nombre = data.get("nombre")
    enlace = data.get("enlace_onedrive")

    if not proyecto_id or not nombre or not enlace:
        return jsonify({"error": "Proyecto, nombre y enlace OneDrive son obligatorios"}), 400

    if not str(enlace).lower().startswith(("http://", "https://")):
        return jsonify({"error": "El enlace OneDrive debe iniciar con http:// o https://"}), 400

    con = get_db()
    proyecto = con.execute("SELECT * FROM proyectos WHERE id = ?", (proyecto_id,)).fetchone()
    if not proyecto:
        con.close()
        return jsonify({"error": "Proyecto no encontrado"}), 404

    cur = con.cursor()
    cur.execute("""
        INSERT INTO documentos (
            proyecto_id, nombre, categoria, etapa, enlace_onedrive,
            descripcion, fecha, usuario, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        proyecto_id,
        nombre,
        data.get("categoria", "General"),
        data.get("etapa", "Concepción"),
        enlace,
        data.get("descripcion", ""),
        data.get("fecha", ""),
        data.get("usuario", ""),
        datetime.now().isoformat(timespec="seconds")
    ))

    doc_id = cur.lastrowid
    con.commit()
    con.close()

    return jsonify({"ok": True, "id": doc_id}), 201


@app.route("/api/documentos/<int:documento_id>", methods=["DELETE"])
def eliminar_documento(documento_id):
    con = get_db()
    doc = con.execute("SELECT * FROM documentos WHERE id = ?", (documento_id,)).fetchone()

    if not doc:
        con.close()
        return jsonify({"error": "Documento no encontrado"}), 404

    con.execute("DELETE FROM documentos WHERE id = ?", (documento_id,))
    con.commit()
    con.close()

    return jsonify({"ok": True})


@app.route("/api/presupuesto_partidas", methods=["POST"])
def crear_presupuesto_partida_manual():
    data = request.json or {}

    presupuesto_id = data.get("presupuesto_id")
    if not presupuesto_id:
        return jsonify({"error": "Presupuesto no indicado"}), 400

    con = get_db()
    presupuesto = con.execute("SELECT * FROM presupuestos WHERE id = ?", (presupuesto_id,)).fetchone()

    if not presupuesto:
        con.close()
        return jsonify({"error": "Presupuesto no encontrado"}), 404

    proyecto_id = presupuesto["proyecto_id"]
    moneda = data.get("moneda") or presupuesto["moneda"] or "USD"

    cur = con.cursor()
    cur.execute("""
        INSERT INTO presupuesto_partidas (
            presupuesto_id, proyecto_id, item, orden, categoria, partida, descripcion,
            proveedor, oc, cantidad, costo_estimado, costo_real, moneda, fecha, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        presupuesto_id,
        proyecto_id,
        data.get("item", ""),
        orden_desde_item(data.get("item", ""), 999999),
        data.get("categoria", "General"),
        data.get("partida", data.get("item", "")),
        data.get("descripcion", ""),
        data.get("proveedor", ""),
        data.get("oc", ""),
        to_float(data.get("cantidad"), 1),
        to_float(data.get("costo_estimado"), 0),
        to_float(data.get("costo_real"), 0),
        moneda,
        data.get("fecha", ""),
        datetime.now().isoformat(timespec="seconds")
    ))

    partida_id = cur.lastrowid
    total = recalcular_costo_total(con, proyecto_id)

    con.commit()
    con.close()

    return jsonify({"ok": True, "id": partida_id, "total": total}), 201


@app.route("/api/presupuesto_partidas/<int:partida_id>", methods=["PUT"])
def editar_presupuesto_partida(partida_id):
    data = request.json or {}

    campos_permitidos = {
        "item", "categoria", "partida", "descripcion", "proveedor", "oc",
        "cantidad", "costo_estimado", "costo_real", "moneda", "fecha"
    }

    campo = data.get("campo")
    valor = data.get("valor")

    if campo not in campos_permitidos:
        return jsonify({"error": "Campo no permitido"}), 400

    con = get_db()
    partida = con.execute("SELECT * FROM presupuesto_partidas WHERE id = ?", (partida_id,)).fetchone()

    if not partida:
        con.close()
        return jsonify({"error": "Partida no encontrada"}), 404

    if campo in {"cantidad", "costo_estimado", "costo_real"}:
        valor = to_float(valor, 0)

    con.execute(f"UPDATE presupuesto_partidas SET {campo} = ? WHERE id = ?", (valor, partida_id))

    if campo == "item":
        orden = orden_desde_item(valor, partida["orden"] or 999999)
        con.execute("UPDATE presupuesto_partidas SET orden = ? WHERE id = ?", (orden, partida_id))

    total = recalcular_costo_total(con, partida["proyecto_id"])

    con.commit()
    con.close()

    return jsonify({"ok": True, "id": partida_id, "total": total})


@app.route("/api/presupuesto_partidas/<int:partida_id>", methods=["DELETE"])
def eliminar_presupuesto_partida(partida_id):
    con = get_db()
    partida = con.execute("SELECT * FROM presupuesto_partidas WHERE id = ?", (partida_id,)).fetchone()

    if not partida:
        con.close()
        return jsonify({"error": "Partida no encontrada"}), 404

    proyecto_id = partida["proyecto_id"]

    con.execute("DELETE FROM presupuesto_partidas WHERE id = ?", (partida_id,))
    total = recalcular_costo_total(con, proyecto_id)

    con.commit()
    con.close()

    return jsonify({"ok": True, "id": partida_id, "total": total})


@app.route("/api/presupuestos/<int:presupuesto_id>/categorias", methods=["GET"])
def categorias_presupuesto(presupuesto_id):
    con = get_db()
    rows = con.execute("""
        SELECT categoria,
               COALESCE(SUM(costo_estimado), 0) AS costo_estimado,
               COALESCE(SUM(costo_real), 0) AS costo_real,
               COUNT(*) AS partidas
        FROM presupuesto_partidas
        WHERE presupuesto_id = ?
        GROUP BY categoria
        ORDER BY MIN(orden), categoria ASC
    """, (presupuesto_id,)).fetchall()
    con.close()

    return jsonify([dict(r) for r in rows])


@app.route("/api/presupuestos/<int:presupuesto_id>/duplicar", methods=["POST"])
def duplicar_presupuesto(presupuesto_id):
    data = request.json or {}

    con = get_db()
    presupuesto = con.execute(
        "SELECT * FROM presupuestos WHERE id = ?",
        (presupuesto_id,)
    ).fetchone()

    if not presupuesto:
        con.close()
        return jsonify({"error": "Presupuesto no encontrado"}), 404

    proyecto_destino_id = data.get("proyecto_id") or presupuesto["proyecto_id"]

    proyecto_destino = con.execute(
        "SELECT * FROM proyectos WHERE id = ?",
        (proyecto_destino_id,)
    ).fetchone()

    if not proyecto_destino:
        con.close()
        return jsonify({"error": "Proyecto / OP destino no encontrado"}), 404

    nuevo_nombre = data.get("nombre") or f"{presupuesto['nombre']} - Copia"

    cur = con.cursor()
    cur.execute("""
        INSERT INTO presupuestos (
            proyecto_id, nombre, descripcion, moneda, estado, created_at
        ) VALUES (?, ?, ?, ?, ?, ?)
    """, (
        proyecto_destino_id,
        nuevo_nombre,
        data.get("descripcion") or presupuesto["descripcion"] or "",
        data.get("moneda") or proyecto_destino["moneda"] or presupuesto["moneda"] or "USD",
        "activo",
        datetime.now().isoformat(timespec="seconds")
    ))

    nuevo_id = cur.lastrowid

    partidas = con.execute("""
        SELECT *
        FROM presupuesto_partidas
        WHERE presupuesto_id = ?
        ORDER BY orden ASC, id ASC
    """, (presupuesto_id,)).fetchall()

    for p in partidas:
        cur.execute("""
            INSERT INTO presupuesto_partidas (
                presupuesto_id, proyecto_id, item, orden, categoria, partida, descripcion,
                proveedor, oc, cantidad, costo_estimado, costo_real, moneda, fecha, estado, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            nuevo_id,
            proyecto_destino_id,
            p["item"],
            p["orden"],
            p["categoria"],
            p["partida"],
            p["descripcion"],
            p["proveedor"],
            p["oc"],
            p["cantidad"],
            p["costo_estimado"],
            p["costo_real"],
            data.get("moneda") or proyecto_destino["moneda"] or p["moneda"] or "USD",
            p["fecha"],
            p["estado"] if "estado" in p.keys() else "presupuestado",
            datetime.now().isoformat(timespec="seconds")
        ))

    total_destino = recalcular_costo_total(con, proyecto_destino_id)

    # Si se duplicó hacia otra OP, también recalcular el proyecto origen por seguridad.
    try:
        if int(proyecto_destino_id) != int(presupuesto["proyecto_id"]):
            recalcular_costo_total(con, presupuesto["proyecto_id"])
    except Exception:
        pass

    con.commit()
    con.close()

    return jsonify({
        "ok": True,
        "id": nuevo_id,
        "nombre": nuevo_nombre,
        "proyecto_id": proyecto_destino_id,
        "partidas_copiadas": len(partidas),
        "total": total_destino
    }), 201

if __name__ == "__main__":
    init_db()
    app.run(debug=True)
