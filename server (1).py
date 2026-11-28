"""
CleanLife - API RESTful (Python, solo librería estándar) + servidor del frontend Vue.js

Ejecutar:  python server.py
Abrir:     http://localhost:8000
Variables: ADMIN_PASSWORD, SECRET_KEY, DB_PATH, PORT, TRUST_PROXY, SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASS, SMTP_FROM
"""
import os
import re
import json
import hmac
import time
import sqlite3
import hashlib
import threading
import mimetypes
import base64
import datetime
import secrets
import smtplib
import ssl
from email.message import EmailMessage
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
BASE = os.path.dirname(os.path.abspath(__file__))
PUBLIC = os.path.realpath(os.path.join(BASE, "public"))
DB_PATH = os.environ.get("DB_PATH", os.path.join(BASE, "CleanLife.db"))
# Carpeta donde se guardan las fotos subidas desde el panel (en hosting: usar el disco persistente)
IMG_DIR = os.path.realpath(os.environ.get("IMG_DIR", os.path.join(PUBLIC, "img")))

ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "cambiar123")
SECRET = os.environ.get("SECRET_KEY", "clave-de-ejemplo-cambiala").encode()
PORT = int(os.environ.get("PORT", "8000"))
TRUST_PROXY = os.environ.get("TRUST_PROXY") == "1"  # poner 1 si el hosting usa proxy

# ---- Correo (opcional). Sin SMTP_HOST la página funciona igual, solo no envía correos ----
SMTP_HOST = os.environ.get("SMTP_HOST", "")            # ej.: smtp.gmail.com
SMTP_PORT = int(os.environ.get("SMTP_PORT", "587"))    # 587 (STARTTLS) o 465 (SSL)
SMTP_USER = os.environ.get("SMTP_USER", "")
SMTP_PASS = os.environ.get("SMTP_PASS", "")            # en Gmail: "contraseña de aplicación"
SMTP_FROM = os.environ.get("SMTP_FROM", SMTP_USER)
EMPRESA = "CleanLife"

CATEGORIAS = ["Hogar", "Cocina", "Baños", "Lavandería"]

# ---- Servicios de limpieza (personas) ----
SERVICIOS = ["Limpieza general del hogar", "Limpieza profunda", "Limpieza de oficinas y locales",
             "Limpieza de cocina y baños", "Lavado de ventanas", "Limpieza después de construcción"]
TIPOS_LUGAR = ["Casa", "Apartamento", "Oficina", "Local comercial", "Otro"]
ESTADOS_PROF = ["Pendiente", "Aprobado", "Rechazado"]
ESTADOS_SOL = ["Nueva", "Confirmada", "Asignada", "Completada", "Cancelada"]

SEED = [  # (nombre, categoría, precio, descripción, imagen) - productos iniciales con su foto en public/img
    ("Limpiador de baños", "Baños", 3.80, "Remueve sarro y moho. Brillo inmediato", "/img/356862ff448bf151.jpg"),
    ("Limpia vidrios", "Hogar", 3.25, "Remueve polvo y huellas.", "/img/dd7640c6b06dd21f.jpg"),
    ("Lava platos liquido", "Cocina", 2.50, "Rinde más, cuida tus manos.", "/img/821ad098d8ac6d4c.jpg"),
    ("Limpia Tinas", "Baños", 6.00, "Suave y limpia rápido.", "/img/5c04808d5f3ee172.jpg"),
    ("Jabón para piso", "Hogar", 5.35, "Concentrado diseñado para remover suciedad, grasa y manchas del suelo", "/img/c89e326949d18bcd.png"),
    ("Desengrasante de cocina", "Cocina", 4.75, "Remueve las manchas a la primera pasada.", "/img/bcc5e9f0138b1564.png"),
]

# CSP: solo permite recursos propios y Vue desde unpkg.
# 'unsafe-eval' es necesario porque Vue compila las plantillas en el navegador.
# Con un proyecto compilado (Vite) se puede quitar.
CSP = ("default-src 'self'; script-src 'self' https://unpkg.com 'unsafe-eval'; "
       "style-src 'self'; img-src 'self' data:; connect-src 'self'; "
       "frame-ancestors 'none'; base-uri 'self'; form-action 'self'")


# ------------------------------------------------------------ Base de datos
def db():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con


def init_db():
    con = db()
    con.executescript("""
        CREATE TABLE IF NOT EXISTS productos(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre TEXT NOT NULL, categoria TEXT NOT NULL, precio REAL NOT NULL,
            descripcion TEXT NOT NULL DEFAULT '', icono TEXT NOT NULL DEFAULT '🧽',
            imagen TEXT NOT NULL DEFAULT '',
            creado TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS mensajes(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre TEXT NOT NULL, correo TEXT NOT NULL, telefono TEXT NOT NULL DEFAULT '',
            mensaje TEXT NOT NULL, creado TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS profesionales(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre TEXT NOT NULL, telefono TEXT NOT NULL, correo TEXT NOT NULL,
            zona TEXT NOT NULL, servicios TEXT NOT NULL, experiencia INTEGER NOT NULL DEFAULT 0,
            descripcion TEXT NOT NULL DEFAULT '', estado TEXT NOT NULL DEFAULT 'Pendiente',
            creado TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS solicitudes(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre TEXT NOT NULL, correo TEXT NOT NULL, telefono TEXT NOT NULL,
            tipo TEXT NOT NULL, servicio TEXT NOT NULL, zona TEXT NOT NULL,
            fecha TEXT NOT NULL, detalles TEXT NOT NULL DEFAULT '',
            estado TEXT NOT NULL DEFAULT 'Nueva', profesional_id INTEGER,
            creado TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
    """)
    # Migración: si la base de datos es anterior, agregar la columna "imagen"
    cols = [r["name"] for r in con.execute("PRAGMA table_info(productos)")]
    if "imagen" not in cols:
        con.execute("ALTER TABLE productos ADD COLUMN imagen TEXT NOT NULL DEFAULT ''")
    if con.execute("SELECT COUNT(*) FROM productos").fetchone()[0] == 0:
        con.executemany(
            "INSERT INTO productos(nombre,categoria,precio,descripcion,imagen) VALUES (?,?,?,?,?)", SEED)
    # Migración: notas internas del administrador en las solicitudes
    cols = [r["name"] for r in con.execute("PRAGMA table_info(solicitudes)")]
    if "notas" not in cols:
        con.execute("ALTER TABLE solicitudes ADD COLUMN notas TEXT NOT NULL DEFAULT ''")
    con.commit()
    con.close()


# ------------------------------------------------------------ Seguridad
def make_token():
    exp = str(int(time.time()) + 8 * 3600)
    sig = hmac.new(SECRET, exp.encode(), hashlib.sha256).hexdigest()
    return f"{exp}.{sig}"


def valid_token(tok):
    try:
        exp, sig = tok.split(".")
        good = hmac.new(SECRET, exp.encode(), hashlib.sha256).hexdigest()
        return hmac.compare_digest(sig, good) and int(exp) > time.time()
    except Exception:
        return False


_intentos, _lock = {}, threading.Lock()


def bloqueado(clave, maximo, ventana):
    """Limita peticiones por IP (defensa contra fuerza bruta y spam)."""
    with _lock:
        ahora = time.time()
        lst = [t for t in _intentos.get(clave, []) if ahora - t < ventana]
        _intentos[clave] = lst
        return len(lst) >= maximo


def registrar(clave):
    with _lock:
        _intentos.setdefault(clave, []).append(time.time())


def _enviar_correo(destino, asunto, cuerpo):
    try:
        msg = EmailMessage()
        msg["Subject"], msg["From"], msg["To"] = asunto, SMTP_FROM, destino
        msg.set_content(cuerpo)
        ctx = ssl.create_default_context()
        if SMTP_PORT == 465:
            with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, context=ctx, timeout=15) as srv:
                srv.login(SMTP_USER, SMTP_PASS); srv.send_message(msg)
        else:
            with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=15) as srv:
                srv.starttls(context=ctx); srv.login(SMTP_USER, SMTP_PASS); srv.send_message(msg)
    except Exception as e:  # un fallo de correo nunca debe tumbar la solicitud
        print("AVISO: no se pudo enviar el correo:", type(e).__name__)


def enviar_correo(destino, asunto, cuerpo):
    """Envía en segundo plano para no hacer esperar al cliente."""
    if not (SMTP_HOST and SMTP_USER and SMTP_PASS):
        return
    threading.Thread(target=_enviar_correo, args=(destino, asunto, cuerpo), daemon=True).start()


MENSAJES_ESTADO = {
    "Nueva": "Recibimos tu solicitud. Nuestro equipo la revisará y te contactará para confirmar el servicio.",
    "Confirmada": "¡Tu servicio fue confirmado!",
    "Asignada": "Ya asignamos a un profesional para tu servicio.",
    "Completada": "Tu servicio fue completado. ¡Gracias por confiar en nosotros!",
    "Cancelada": "Tu solicitud fue cancelada. Si fue un error, escríbenos o responde este correo.",
}


def correo_estado(sol, estado, profesional):
    """sol = fila con nombre, correo, servicio, fecha, id."""
    numero = f"SV-{sol['id']:05d}"
    lineas = [f"Hola {sol['nombre']},", "", MENSAJES_ESTADO.get(estado, ""), "",
              f"Solicitud: {numero}", f"Estado: {estado}", f"Servicio: {sol['servicio']}",
              f"Fecha deseada: {sol['fecha']}"]
    if profesional:
        lineas.append(f"Profesional: {profesional.split()[0]}")
    lineas += ["", f"Puedes consultar tu solicitud en nuestra página, en \"Mi solicitud\", con tu número y este correo.",
               "", f"— {EMPRESA}"]
    enviar_correo(sol["correo"], f"{EMPRESA}: solicitud {numero} - {estado}", "\n".join(lineas))


class ApiError(Exception):
    def __init__(self, status, msg):
        self.status, self.msg = status, msg


# ------------------------------------------------------------ Validación
def limpiar_producto(d):
    nombre = str(d.get("nombre", "")).strip()
    if not 2 <= len(nombre) <= 120:
        raise ApiError(400, "El nombre debe tener entre 2 y 120 caracteres.")
    if d.get("categoria") not in CATEGORIAS:
        raise ApiError(400, "Categoría no válida.")
    try:
        precio = float(d.get("precio"))
    except (TypeError, ValueError):
        raise ApiError(400, "El precio debe ser un número.")
    if not 0 <= precio <= 100000:
        raise ApiError(400, "El precio debe estar entre 0 y 100000.")
    img = str(d.get("imagen", "")).strip()
    if img and (not re.fullmatch(r"/img/[A-Za-z0-9_.-]{1,80}", img) or ".." in img):
        raise ApiError(400, "Imagen no válida.")
    return (nombre, d["categoria"], round(precio, 2),
            str(d.get("descripcion", "")).strip()[:300], "", img)


def _texto(d, campo, minimo, maximo, msg):
    v = str(d.get(campo, "")).strip()
    if not minimo <= len(v) <= maximo:
        raise ApiError(400, msg)
    return v


def _correo(d):
    c = str(d.get("correo", "")).strip()
    if len(c) > 120 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", c):
        raise ApiError(400, "Escribe un correo válido.")
    return c


def limpiar_profesional(d):
    nombre = _texto(d, "nombre", 2, 100, "Escribe tu nombre (2 a 100 caracteres).")
    telefono = _texto(d, "telefono", 6, 30, "Escribe un teléfono de contacto.")
    correo = _correo(d)
    zona = _texto(d, "zona", 2, 100, "Escribe la zona donde trabajas.")
    servicios = d.get("servicios")
    if not isinstance(servicios, list) or not servicios or any(s not in SERVICIOS for s in servicios):
        raise ApiError(400, "Elige al menos un servicio de la lista.")
    servicios = [s for s in SERVICIOS if s in servicios]  # sin repetidos y en orden
    try:
        experiencia = int(d.get("experiencia", 0))
    except (TypeError, ValueError):
        raise ApiError(400, "Los años de experiencia deben ser un número.")
    if not 0 <= experiencia <= 60:
        raise ApiError(400, "Los años de experiencia deben estar entre 0 y 60.")
    descripcion = str(d.get("descripcion", "")).strip()
    if len(descripcion) > 500:
        raise ApiError(400, "La descripción no puede superar 500 caracteres.")
    if d.get("acepta") is not True:
        raise ApiError(400, "Debes aceptar el uso de tus datos para poder registrarte.")
    return (nombre, telefono, correo, zona, " | ".join(servicios), experiencia, descripcion)


def limpiar_solicitud(d):
    nombre = _texto(d, "nombre", 2, 100, "Escribe tu nombre (2 a 100 caracteres).")
    correo = _correo(d)
    telefono = _texto(d, "telefono", 6, 30, "Escribe un teléfono de contacto.")
    if d.get("tipo") not in TIPOS_LUGAR:
        raise ApiError(400, "Elige el tipo de lugar.")
    if d.get("servicio") not in SERVICIOS:
        raise ApiError(400, "Elige un servicio de la lista.")
    zona = _texto(d, "zona", 2, 120, "Escribe la zona o dirección del servicio.")
    try:
        fecha = datetime.date.fromisoformat(str(d.get("fecha", "")).strip())
    except ValueError:
        raise ApiError(400, "Elige una fecha válida.")
    hoy = datetime.date.today()
    if fecha < hoy - datetime.timedelta(days=1) or fecha > hoy + datetime.timedelta(days=365):
        raise ApiError(400, "La fecha debe ser de hoy en adelante (máximo un año).")
    detalles = str(d.get("detalles", "")).strip()
    if len(detalles) > 1000:
        raise ApiError(400, "Los detalles no pueden superar 1000 caracteres.")
    prof = d.get("profesional_id")
    if prof in (None, ""):
        prof = None
    else:
        try:
            prof = int(prof)
        except (TypeError, ValueError):
            raise ApiError(400, "Profesional no válido.")
    return (nombre, correo, telefono, d["tipo"], d["servicio"], zona, fecha.isoformat(), detalles, prof)


def prof_a_dict(f, privado=False):
    """Versión pública: solo primer nombre, zona y servicios. Los datos de contacto son solo para el admin."""
    d = {"id": f["id"], "nombre": f["nombre"] if privado else f["nombre"].split()[0],
         "zona": f["zona"], "servicios": f["servicios"].split(" | "),
         "experiencia": f["experiencia"], "descripcion": f["descripcion"]}
    if privado:
        d.update(telefono=f["telefono"], correo=f["correo"], estado=f["estado"], creado=f["creado"])
    return d


def limpiar_mensaje(d):
    nombre = str(d.get("nombre", "")).strip()
    correo = str(d.get("correo", "")).strip()
    mensaje = str(d.get("mensaje", "")).strip()
    if not 2 <= len(nombre) <= 100:
        raise ApiError(400, "Escribe tu nombre (2 a 100 caracteres).")
    if len(correo) > 120 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", correo):
        raise ApiError(400, "Escribe un correo válido.")
    if not 5 <= len(mensaje) <= 2000:
        raise ApiError(400, "El mensaje debe tener entre 5 y 2000 caracteres.")
    return nombre, correo, str(d.get("telefono", "")).strip()[:30], mensaje


# ------------------------------------------------------------ Servidor
class Handler(BaseHTTPRequestHandler):
    server_version = "BrilloPlus/2.0"

    def log_message(self, fmt, *args):
        print("%s - %s" % (self.address_string(), fmt % args))

    def ip(self):
        if TRUST_PROXY:
            return self.headers.get("X-Forwarded-For", "").split(",")[0].strip() or self.client_address[0]
        return self.client_address[0]

    def responder(self, status, body=b"", ctype="application/json; charset=utf-8", extra=None):
        self.send_response(status)
        if status != 204:
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "same-origin")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if status != 204:
            self.wfile.write(body)

    def json(self, data, status=200):
        self.responder(status, json.dumps(data, ensure_ascii=False).encode())

    def leer_json(self, maximo=20000):
        n = int(self.headers.get("Content-Length") or 0)
        if n > maximo:
            raise ApiError(413, "Petición demasiado grande.")
        try:
            d = json.loads(self.rfile.read(n) or b"{}")
        except ValueError:
            raise ApiError(400, "JSON inválido.")
        if not isinstance(d, dict):
            raise ApiError(400, "Se esperaba un objeto JSON.")
        return d

    def exigir_admin(self):
        h = self.headers.get("Authorization", "")
        if not (h.startswith("Bearer ") and valid_token(h[7:])):
            raise ApiError(401, "No autorizado. Inicia sesión.")

    # --- enrutador
    def do_GET(self): self.despachar("GET")
    def do_POST(self): self.despachar("POST")
    def do_PUT(self): self.despachar("PUT")
    def do_DELETE(self): self.despachar("DELETE")

    def despachar(self, metodo):
        u = urlparse(self.path)
        path = u.path.rstrip("/") or "/"
        try:
            if path.startswith("/api/"):
                self.api(metodo, path, {k: v[0] for k, v in parse_qs(u.query).items()})
            elif metodo == "GET":
                self.estatico(path)
            else:
                raise ApiError(405, "Método no permitido.")
        except ApiError as ex:
            self.json({"error": ex.msg}, ex.status)
        except Exception as ex:  # no mostrar detalles internos al cliente
            print("ERROR:", repr(ex))
            self.json({"error": "Error interno del servidor."}, 500)

    # --- API REST
    def api(self, metodo, path, qs):
        if path == "/api/categorias" and metodo == "GET":
            return self.json(CATEGORIAS)

        if path == "/api/login" and metodo == "POST":
            clave_ip = "login:" + self.ip()
            if bloqueado(clave_ip, 5, 300):
                raise ApiError(429, "Demasiados intentos fallidos. Espera 5 minutos.")
            d = self.leer_json()
            if hmac.compare_digest(str(d.get("clave", "")).encode(), ADMIN_PASSWORD.encode()):
                return self.json({"token": make_token()})
            registrar(clave_ip)
            time.sleep(0.5)
            raise ApiError(401, "Contraseña incorrecta.")

        if path == "/api/imagen" and metodo == "POST":
            self.exigir_admin()
            d = self.leer_json(3_000_000)
            try:
                raw = base64.b64decode(str(d.get("datos", "")), validate=True)
            except Exception:
                raise ApiError(400, "Imagen inválida.")
            if len(raw) > 2_000_000:
                raise ApiError(413, "La imagen supera 2 MB.")
            # Se verifica el contenido real del archivo, no solo la extensión
            if raw.startswith(b"\xff\xd8\xff"):
                ext = "jpg"
            elif raw.startswith(b"\x89PNG\r\n\x1a\n"):
                ext = "png"
            elif raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
                ext = "webp"
            else:
                raise ApiError(400, "Solo se permiten imágenes JPG, PNG o WEBP.")
            os.makedirs(IMG_DIR, exist_ok=True)
            nombre = secrets.token_hex(8) + "." + ext  # nombre aleatorio: el usuario no elige la ruta
            with open(os.path.join(IMG_DIR, nombre), "wb") as f:
                f.write(raw)
            return self.json({"imagen": "/img/" + nombre}, 201)

        if path == "/api/productos":
            if metodo == "GET":
                sql, args = "SELECT * FROM productos WHERE 1=1", []
                if qs.get("cat") in CATEGORIAS:
                    sql += " AND categoria=?"; args.append(qs["cat"])
                if qs.get("q"):
                    sql += " AND (nombre LIKE ? OR descripcion LIKE ?)"
                    args += ["%" + qs["q"][:60] + "%"] * 2
                con = db()
                filas = [dict(r) for r in con.execute(sql + " ORDER BY id DESC", args)]
                con.close()
                return self.json(filas)
            if metodo == "POST":
                self.exigir_admin()
                datos = limpiar_producto(self.leer_json())
                con = db()
                cur = con.execute(
                    "INSERT INTO productos(nombre,categoria,precio,descripcion,icono,imagen) VALUES (?,?,?,?,?,?)", datos)
                con.commit()
                nuevo = dict(con.execute("SELECT * FROM productos WHERE id=?", (cur.lastrowid,)).fetchone())
                con.close()
                return self.json(nuevo, 201)

        m = re.fullmatch(r"/api/productos/(\d+)", path)
        if m:
            pid = int(m.group(1))
            con = db()
            try:
                fila = con.execute("SELECT * FROM productos WHERE id=?", (pid,)).fetchone()
                if not fila:
                    raise ApiError(404, "Producto no encontrado.")
                if metodo == "GET":
                    return self.json(dict(fila))
                self.exigir_admin()
                if metodo == "PUT":
                    datos = limpiar_producto(self.leer_json())
                    con.execute("UPDATE productos SET nombre=?,categoria=?,precio=?,descripcion=?,icono=?,imagen=? WHERE id=?",
                                datos + (pid,))
                    con.commit()
                    return self.json(dict(con.execute("SELECT * FROM productos WHERE id=?", (pid,)).fetchone()))
                if metodo == "DELETE":
                    con.execute("DELETE FROM productos WHERE id=?", (pid,))
                    con.commit()
                    return self.responder(204)
            finally:
                con.close()

        # ---------------- Servicios de limpieza
        if path == "/api/servicios" and metodo == "GET":
            return self.json({"servicios": SERVICIOS, "tipos": TIPOS_LUGAR})

        if path == "/api/profesionales":
            if metodo == "POST":
                clave_ip = "prof:" + self.ip()
                if bloqueado(clave_ip, 3, 600):
                    raise ApiError(429, "Demasiados registros desde esta conexión. Intenta más tarde.")
                datos = limpiar_profesional(self.leer_json())
                registrar(clave_ip)
                con = db()
                con.execute("INSERT INTO profesionales(nombre,telefono,correo,zona,servicios,experiencia,descripcion)"
                            " VALUES (?,?,?,?,?,?,?)", datos)
                con.commit(); con.close()
                return self.json({"ok": True}, 201)
            if metodo == "GET":  # lista pública: solo aprobados y SIN datos de contacto
                con = db()
                filas = con.execute("SELECT * FROM profesionales WHERE estado='Aprobado' ORDER BY id DESC").fetchall()
                con.close()
                return self.json([prof_a_dict(f) for f in filas])

        if path == "/api/admin/profesionales" and metodo == "GET":
            self.exigir_admin()
            con = db()
            filas = con.execute("SELECT * FROM profesionales ORDER BY id DESC LIMIT 300").fetchall()
            con.close()
            return self.json([prof_a_dict(f, privado=True) for f in filas])

        m = re.fullmatch(r"/api/profesionales/(\d+)", path)
        if m and metodo in ("PUT", "DELETE"):
            self.exigir_admin()
            pid = int(m.group(1))
            con = db()
            try:
                if not con.execute("SELECT 1 FROM profesionales WHERE id=?", (pid,)).fetchone():
                    raise ApiError(404, "Profesional no encontrado.")
                if metodo == "PUT":
                    estado = self.leer_json().get("estado")
                    if estado not in ESTADOS_PROF:
                        raise ApiError(400, "Estado no válido.")
                    con.execute("UPDATE profesionales SET estado=? WHERE id=?", (estado, pid))
                    if estado != "Aprobado":  # si ya no está aprobado, se le quitan los trabajos asignados
                        con.execute("UPDATE solicitudes SET profesional_id=NULL WHERE profesional_id=?", (pid,))
                    con.commit()
                    return self.json({"id": pid, "estado": estado})
                con.execute("UPDATE solicitudes SET profesional_id=NULL WHERE profesional_id=?", (pid,))
                con.execute("DELETE FROM profesionales WHERE id=?", (pid,))
                con.commit()
                return self.responder(204)
            finally:
                con.close()

        if path == "/api/solicitudes/consulta" and metodo == "POST":
            clave_ip = "con:" + self.ip()
            if bloqueado(clave_ip, 10, 600):
                raise ApiError(429, "Demasiadas consultas. Intenta más tarde.")
            registrar(clave_ip)
            d = self.leer_json()
            m = re.fullmatch(r"(?i)\s*SV-?(\d{1,8})\s*", str(d.get("numero", "")))
            correo = str(d.get("correo", "")).strip().lower()
            con = db()
            try:
                fila = con.execute(
                    "SELECT s.id, s.servicio, s.fecha, s.estado, s.correo, p.nombre AS profesional "
                    "FROM solicitudes s LEFT JOIN profesionales p ON p.id = s.profesional_id WHERE s.id=?",
                    (int(m.group(1)) if m else -1,)).fetchone()
            finally:
                con.close()
            # Mismo error si el número no existe o el correo no coincide (no revela cuáles solicitudes existen)
            if not fila or not hmac.compare_digest(fila["correo"].lower(), correo):
                raise ApiError(404, "No encontramos una solicitud con esos datos.")
            return self.json({"numero": f"SV-{fila['id']:05d}", "estado": fila["estado"],
                              "servicio": fila["servicio"], "fecha": fila["fecha"],
                              "profesional": fila["profesional"].split()[0] if fila["profesional"] else None})

        if path == "/api/solicitudes":
            if metodo == "POST":
                clave_ip = "sol:" + self.ip()
                if bloqueado(clave_ip, 5, 600):
                    raise ApiError(429, "Demasiadas solicitudes seguidas. Intenta más tarde.")
                datos = limpiar_solicitud(self.leer_json())
                con = db()
                # Si el cliente eligió a un profesional, debe estar aprobado
                if datos[-1] is not None and not con.execute(
                        "SELECT 1 FROM profesionales WHERE id=? AND estado='Aprobado'", (datos[-1],)).fetchone():
                    con.close()
                    raise ApiError(400, "Ese profesional ya no está disponible. Elige otro o déjalo sin asignar.")
                registrar(clave_ip)
                cur = con.execute("INSERT INTO solicitudes(nombre,correo,telefono,tipo,servicio,zona,fecha,detalles,profesional_id)"
                                  " VALUES (?,?,?,?,?,?,?,?,?)", datos)
                con.commit()
                numero = f"SV-{cur.lastrowid:05d}"
                con.close()
                correo_estado({"id": cur.lastrowid, "nombre": datos[0], "correo": datos[1],
                               "servicio": datos[4], "fecha": datos[6]}, "Nueva", None)
                return self.json({"numero": numero}, 201)
            if metodo == "GET":
                self.exigir_admin()
                con = db()
                filas = [dict(r) for r in con.execute(
                    "SELECT s.*, p.nombre AS profesional FROM solicitudes s "
                    "LEFT JOIN profesionales p ON p.id = s.profesional_id ORDER BY s.id DESC LIMIT 300")]
                con.close()
                return self.json(filas)

        m = re.fullmatch(r"/api/solicitudes/(\d+)", path)
        if m and metodo in ("PUT", "DELETE"):
            self.exigir_admin()
            sid = int(m.group(1))
            con = db()
            try:
                antes = con.execute("SELECT * FROM solicitudes WHERE id=?", (sid,)).fetchone()
                if not antes:
                    raise ApiError(404, "Solicitud no encontrada.")
                if metodo == "PUT":
                    d = self.leer_json()
                    cambios, args = [], []  # solo fragmentos fijos en el SQL; los valores van como parámetros
                    if "estado" in d:
                        if d["estado"] not in ESTADOS_SOL:
                            raise ApiError(400, "Estado no válido.")
                        cambios.append("estado=?"); args.append(d["estado"])
                    if "profesional_id" in d:
                        prof = d["profesional_id"]
                        if prof in (None, ""):
                            cambios.append("profesional_id=NULL")
                        else:
                            try:
                                prof = int(prof)
                            except (TypeError, ValueError):
                                raise ApiError(400, "Profesional no válido.")
                            if not con.execute("SELECT 1 FROM profesionales WHERE id=? AND estado='Aprobado'",
                                               (prof,)).fetchone():
                                raise ApiError(400, "Solo puedes asignar profesionales aprobados.")
                            cambios.append("profesional_id=?"); args.append(prof)
                            if "estado" not in d:
                                cambios.append("estado=?"); args.append("Asignada")
                    if "notas" in d:
                        notas = d["notas"]
                        if not isinstance(notas, str) or len(notas) > 1000:
                            raise ApiError(400, "Las notas deben ser texto de máximo 1000 caracteres.")
                        cambios.append("notas=?"); args.append(notas.strip())
                    if not cambios:
                        raise ApiError(400, "No hay nada que actualizar.")
                    con.execute("UPDATE solicitudes SET " + ", ".join(cambios) + " WHERE id=?", args + [sid])
                    con.commit()
                    fila = con.execute(
                        "SELECT s.id, s.estado, s.notas, s.profesional_id, p.nombre AS profesional FROM solicitudes s "
                        "LEFT JOIN profesionales p ON p.id = s.profesional_id WHERE s.id=?", (sid,)).fetchone()
                    if fila["estado"] != antes["estado"]:  # solo si el estado cambió
                        correo_estado(antes, fila["estado"], fila["profesional"])
                    return self.json(dict(fila))
                con.execute("DELETE FROM solicitudes WHERE id=?", (sid,))
                con.commit()
                return self.responder(204)
            finally:
                con.close()

        if path == "/api/mensajes":
            if metodo == "POST":
                clave_ip = "msg:" + self.ip()
                if bloqueado(clave_ip, 5, 60):
                    raise ApiError(429, "Demasiados mensajes. Intenta en un minuto.")
                datos = limpiar_mensaje(self.leer_json())
                registrar(clave_ip)
                con = db()
                con.execute("INSERT INTO mensajes(nombre,correo,telefono,mensaje) VALUES (?,?,?,?)", datos)
                con.commit(); con.close()
                return self.json({"ok": True}, 201)
            if metodo == "GET":
                self.exigir_admin()
                con = db()
                filas = [dict(r) for r in con.execute("SELECT * FROM mensajes ORDER BY id DESC LIMIT 200")]
                con.close()
                return self.json(filas)

        m = re.fullmatch(r"/api/mensajes/(\d+)", path)
        if m and metodo == "DELETE":
            self.exigir_admin()
            con = db()
            con.execute("DELETE FROM mensajes WHERE id=?", (int(m.group(1)),))
            con.commit(); con.close()
            return self.responder(204)

        raise ApiError(404, "Ruta no encontrada.")

    # --- archivos del frontend (solo dentro de /public)
    def estatico(self, path):
        if path == "/":
            path = "/index.html"
        if path.startswith("/img/"):
            raiz, rel = IMG_DIR, path[5:]
        else:
            raiz, rel = PUBLIC, path.lstrip("/")
        full = os.path.realpath(os.path.join(raiz, rel))
        if not full.startswith(raiz + os.sep) or not os.path.isfile(full):
            raise ApiError(404, "Página no encontrada.")  # evita path traversal (../)
        ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
        if full.endswith(".js"):
            ctype = "text/javascript"
        with open(full, "rb") as f:
            self.responder(200, f.read(), ctype + ("; charset=utf-8" if ctype.startswith("text/") else ""),
                           {"Cache-Control": "no-cache"})


if __name__ == "__main__":
    init_db()
    if ADMIN_PASSWORD == "cambiar123":
        print("AVISO: usas la contraseña de ejemplo. Define ADMIN_PASSWORD y SECRET_KEY antes de publicar.")
    print(f"Servidor en http://localhost:{PORT}")
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
