"""Monitor personale: server Flask con database Postgres (in produzione) o SQLite (in locale).

Se c'è la variabile DATABASE_URL (per esempio Neon su Vercel) usa Postgres,
altrimenti un file SQLite accanto ad app.py.

Serve index.html e un'API JSON sotto /api. Ogni utente vede solo i propri dati,
più quelli degli amici che hanno accettato una richiesta (o di cui ha accettato la richiesta).
"""
import json
import os
import re
import sqlite3
import secrets
import threading
import webbrowser
from datetime import datetime, timezone
from functools import wraps

from flask import Flask, g, jsonify, request, send_from_directory, session
from werkzeug.security import check_password_hash, generate_password_hash

BASE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("MONITOR_DB", os.path.join(BASE, "monitor.db"))
DATABASE_URL = os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL")
PG = bool(DATABASE_URL)
if PG:
    import psycopg
    from psycopg.rows import dict_row
    IntegrityError = psycopg.IntegrityError
else:
    IntegrityError = sqlite3.IntegrityError

app = Flask(__name__, static_folder=None)
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "1") == "1",
    PERMANENT_SESSION_LIFETIME=60 * 60 * 24 * 30,
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS utenti (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  email TEXT NOT NULL UNIQUE,
  nome TEXT NOT NULL,
  nome_lower TEXT NOT NULL,
  password_hash TEXT NOT NULL,
  creato TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_utenti_nome ON utenti(nome_lower);
CREATE TABLE IF NOT EXISTS impostazioni (
  utente_id INTEGER PRIMARY KEY REFERENCES utenti(id) ON DELETE CASCADE,
  cmd TEXT, nome TEXT, intro TEXT
);
CREATE TABLE IF NOT EXISTS campi (
  id TEXT NOT NULL,
  utente_id INTEGER NOT NULL REFERENCES utenti(id) ON DELETE CASCADE,
  nome TEXT NOT NULL, tipo TEXT NOT NULL, regola TEXT, ordine REAL NOT NULL DEFAULT 0,
  PRIMARY KEY (utente_id, id)
);
CREATE TABLE IF NOT EXISTS obiettivi (
  id TEXT NOT NULL,
  utente_id INTEGER NOT NULL REFERENCES utenti(id) ON DELETE CASCADE,
  titolo TEXT NOT NULL, orizzonte TEXT, scadenza TEXT, progresso INTEGER DEFAULT 0, nota TEXT,
  PRIMARY KEY (utente_id, id)
);
CREATE TABLE IF NOT EXISTS giorni (
  utente_id INTEGER NOT NULL REFERENCES utenti(id) ON DELETE CASCADE,
  data TEXT NOT NULL, valori TEXT NOT NULL DEFAULT '{}', note TEXT, salvato TEXT,
  PRIMARY KEY (utente_id, data)
);
CREATE TABLE IF NOT EXISTS richieste (
  da INTEGER NOT NULL REFERENCES utenti(id) ON DELETE CASCADE,
  a INTEGER NOT NULL REFERENCES utenti(id) ON DELETE CASCADE,
  stato TEXT NOT NULL CHECK (stato IN ('in attesa', 'accettata')),
  creata TEXT NOT NULL, accettata TEXT,
  PRIMARY KEY (da, a)
);
"""

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,40}$")
TIPI = {"sn", "num", "txt"}


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Conn:
    """Stessa interfaccia per SQLite e Postgres: execute con segnaposto ?, commit, close."""

    def __init__(self):
        if PG:
            self.c = psycopg.connect(DATABASE_URL, row_factory=dict_row)
        else:
            self.c = sqlite3.connect(DB_PATH)
            self.c.row_factory = sqlite3.Row
            self.c.execute("PRAGMA foreign_keys = ON")

    def execute(self, sql, params=()):
        if PG:
            return self.c.execute(sql.replace("?", "%s"), params)
        return self.c.execute(sql, params)

    def commit(self):
        self.c.commit()

    def rollback(self):
        self.c.rollback()

    def close(self):
        self.c.close()


def db():
    if "db" not in g:
        g.db = Conn()
    return g.db


@app.teardown_appcontext
def close_db(_):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def init_db():
    if PG:
        with psycopg.connect(DATABASE_URL) as conn:
            for stmt in SCHEMA.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "SERIAL PRIMARY KEY").split(";"):
                if stmt.strip():
                    conn.execute(stmt)
            # Migrazione: l'obiettivo può essere legato a un campo del check-in
            conn.execute("ALTER TABLE obiettivi ADD COLUMN IF NOT EXISTS campo_id TEXT")
        return
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA journal_mode = WAL")
    conn.executescript(SCHEMA)
    # Migrazione: l'obiettivo può essere legato a un campo del check-in
    colonne = [r[1] for r in conn.execute("PRAGMA table_info(obiettivi)")]
    if "campo_id" not in colonne:
        conn.execute("ALTER TABLE obiettivi ADD COLUMN campo_id TEXT")
        conn.commit()
    conn.close()


def chiave_segreta():
    """SECRET_KEY dalla variabile d'ambiente; su Postgres, se manca, la crea una volta e la tiene nel database."""
    if os.environ.get("SECRET_KEY"):
        return os.environ["SECRET_KEY"]
    if not PG:
        return secrets.token_hex(32)
    with psycopg.connect(DATABASE_URL) as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS configurazione (chiave TEXT PRIMARY KEY, valore TEXT NOT NULL)")
        conn.execute("INSERT INTO configurazione (chiave, valore) VALUES ('secret_key', %s) ON CONFLICT DO NOTHING",
                     (secrets.token_hex(32),))
        return conn.execute("SELECT valore FROM configurazione WHERE chiave='secret_key'").fetchone()[0]


def err(msg, code=400):
    return jsonify(errore=msg), code


def body():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def text(v, max_len=500):
    return str(v or "").strip()[:max_len]


def login_required(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        uid = session.get("uid")
        if not uid or not db().execute("SELECT 1 FROM utenti WHERE id=?", (uid,)).fetchone():
            session.clear()
            return err("Accesso richiesto", 401)
        g.uid = uid
        return fn(*a, **kw)
    return wrapper


@app.before_request
def csrf_guard():
    # Le richieste che modificano dati devono arrivare come JSON dalla pagina stessa.
    if request.path.startswith("/api/") and request.method in ("POST", "PUT", "DELETE"):
        if request.headers.get("X-Requested-With") != "monitor":
            return err("Richiesta non valida", 403)


# ---------- Pagina ----------

@app.get("/")
def index():
    return send_from_directory(os.path.join(BASE, "public"), "index.html")


# ---------- Account ----------

def utente_json(row):
    return {"id": row["id"], "nome": row["nome"], "email": row["email"]}


@app.post("/api/registrati")
def registrati():
    d = body()
    email, nome, pw = text(d.get("email"), 200).lower(), text(d.get("nome"), 80), str(d.get("password") or "")
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
        return err("Email non valida")
    if not nome:
        return err("Scrivi il tuo nome")
    if len(pw) < 8:
        return err("La password deve avere almeno 8 caratteri")
    try:
        nuovo = db().execute(
            "INSERT INTO utenti (email, nome, nome_lower, password_hash, creato) VALUES (?,?,?,?,?) RETURNING id",
            (email, nome, nome.lower(), generate_password_hash(pw), now())).fetchone()["id"]
        db().commit()
    except IntegrityError:
        db().rollback()
        return err("Esiste già un account con questa email", 409)
    session.clear()
    session.permanent = True
    session["uid"] = nuovo
    return jsonify(utente_json(db().execute("SELECT * FROM utenti WHERE id=?", (nuovo,)).fetchone()))


@app.post("/api/accedi")
def accedi():
    d = body()
    row = db().execute("SELECT * FROM utenti WHERE email=?", (text(d.get("email"), 200).lower(),)).fetchone()
    if not row or not check_password_hash(row["password_hash"], str(d.get("password") or "")):
        return err("Email o password sbagliate", 401)
    session.clear()
    session.permanent = True
    session["uid"] = row["id"]
    return jsonify(utente_json(row))


@app.post("/api/esci")
def esci():
    session.clear()
    return jsonify(ok=True)


@app.get("/api/io")
@login_required
def io():
    return jsonify(utente_json(db().execute("SELECT * FROM utenti WHERE id=?", (g.uid,)).fetchone()))


@app.put("/api/profilo")
@login_required
def profilo():
    nome = text(body().get("nome"), 80)
    if not nome:
        return err("Scrivi un nome")
    db().execute("UPDATE utenti SET nome=?, nome_lower=? WHERE id=?", (nome, nome.lower(), g.uid))
    db().commit()
    return jsonify(ok=True)


# ---------- Dati personali ----------

def leggi_impostazioni(uid):
    r = db().execute("SELECT cmd, nome, intro FROM impostazioni WHERE utente_id=?", (uid,)).fetchone()
    return dict(r) if r else {}


def leggi_campi(uid):
    rows = db().execute("SELECT id, nome, tipo, regola, ordine FROM campi WHERE utente_id=? ORDER BY ordine, id", (uid,))
    return [dict(r) for r in rows]


def leggi_obiettivi(uid):
    rows = db().execute(
        "SELECT id, campo_id, titolo, orizzonte, scadenza, nota FROM obiettivi WHERE utente_id=? ORDER BY COALESCE(NULLIF(scadenza,''),'9')", (uid,))
    return [dict(r) for r in rows]


def giorno_json(r):
    return {"data": r["data"], "valori": json.loads(r["valori"] or "{}"), "note": r["note"] or "", "salvato": r["salvato"]}


def leggi_giorni(uid, da, a):
    rows = db().execute("SELECT * FROM giorni WHERE utente_id=? AND data BETWEEN ? AND ? ORDER BY data", (uid, da, a))
    return [giorno_json(r) for r in rows]


@app.route("/api/impostazioni", methods=["GET", "PUT"])
@login_required
def impostazioni():
    if request.method == "GET":
        return jsonify(leggi_impostazioni(g.uid))
    d = body()
    s = {"cmd": text(d.get("cmd"), 40) or "ciao", "nome": text(d.get("nome"), 80), "intro": text(d.get("intro"), 200)}
    db().execute("INSERT INTO impostazioni (utente_id, cmd, nome, intro) VALUES (?,?,?,?) "
                 "ON CONFLICT(utente_id) DO UPDATE SET cmd=excluded.cmd, nome=excluded.nome, intro=excluded.intro",
                 (g.uid, s["cmd"], s["nome"], s["intro"]))
    db().commit()
    return jsonify(s)


@app.get("/api/campi")
@login_required
def campi():
    return jsonify(leggi_campi(g.uid))


@app.route("/api/campi/<cid>", methods=["PUT", "DELETE"])
@login_required
def campo(cid):
    if not ID_RE.match(cid):
        return err("Id non valido")
    if request.method == "DELETE":
        db().execute("DELETE FROM campi WHERE utente_id=? AND id=?", (g.uid, cid))
        db().execute("DELETE FROM obiettivi WHERE utente_id=? AND campo_id=?", (g.uid, cid))
    else:
        d = body()
        nome, tipo = text(d.get("nome"), 80), d.get("tipo")
        if not nome or tipo not in TIPI:
            return err("Nome o tipo mancante")
        try:
            ordine = float(d.get("ordine") or 0)
        except (TypeError, ValueError):
            ordine = 0
        db().execute("INSERT INTO campi (id, utente_id, nome, tipo, regola, ordine) VALUES (?,?,?,?,?,?) "
                     "ON CONFLICT(utente_id, id) DO UPDATE SET nome=excluded.nome, tipo=excluded.tipo, regola=excluded.regola, ordine=excluded.ordine",
                     (cid, g.uid, nome, tipo, text(d.get("regola"), 200), ordine))
    db().commit()
    return jsonify(ok=True)


@app.get("/api/obiettivi")
@login_required
def obiettivi():
    return jsonify(leggi_obiettivi(g.uid))


@app.route("/api/obiettivi/<oid>", methods=["PUT", "DELETE"])
@login_required
def obiettivo(oid):
    if not ID_RE.match(oid):
        return err("Id non valido")
    if request.method == "DELETE":
        db().execute("DELETE FROM obiettivi WHERE utente_id=? AND id=?", (g.uid, oid))
    else:
        d = body()
        titolo = text(d.get("titolo"), 200)
        scad = text(d.get("scadenza"), 10)
        if not titolo:
            return err("Scrivi l'obiettivo")
        if scad and not DATE_RE.match(scad):
            return err("Scadenza non valida")
        campo_id = text(d.get("campo_id"), 40)
        if campo_id and not db().execute("SELECT 1 FROM campi WHERE utente_id=? AND id=?", (g.uid, campo_id)).fetchone():
            return err("Campo non trovato")
        db().execute("INSERT INTO obiettivi (id, utente_id, campo_id, titolo, orizzonte, scadenza, nota) VALUES (?,?,?,?,?,?,?) "
                     "ON CONFLICT(utente_id, id) DO UPDATE SET campo_id=excluded.campo_id, titolo=excluded.titolo, orizzonte=excluded.orizzonte, "
                     "scadenza=excluded.scadenza, nota=excluded.nota",
                     (oid, g.uid, campo_id or None, titolo, text(d.get("orizzonte"), 40), scad, text(d.get("nota"), 300)))
    db().commit()
    return jsonify(ok=True)


def intervallo():
    da, a = request.args.get("da", ""), request.args.get("a", "")
    if not DATE_RE.match(da) or not DATE_RE.match(a):
        return None
    return da, a


@app.get("/api/giorni")
@login_required
def giorni():
    r = intervallo()
    if not r:
        return err("Intervallo non valido")
    return jsonify(leggi_giorni(g.uid, *r))


@app.route("/api/giorni/<data>", methods=["GET", "PUT"])
@login_required
def giorno(data):
    if not DATE_RE.match(data):
        return err("Data non valida")
    if request.method == "GET":
        r = db().execute("SELECT * FROM giorni WHERE utente_id=? AND data=?", (g.uid, data)).fetchone()
        return jsonify(giorno_json(r) if r else {"data": data, "valori": {}, "note": ""})
    d = body()
    valori = d.get("valori") if isinstance(d.get("valori"), dict) else {}
    valori = {str(k)[:60]: text(v, 300) for k, v in list(valori.items())[:100]}
    db().execute("INSERT INTO giorni (utente_id, data, valori, note, salvato) VALUES (?,?,?,?,?) "
                 "ON CONFLICT(utente_id, data) DO UPDATE SET valori=excluded.valori, note=excluded.note, salvato=excluded.salvato",
                 (g.uid, data, json.dumps(valori, ensure_ascii=False), text(d.get("note"), 2000), now()))
    db().commit()
    return jsonify(ok=True)


@app.get("/api/esporta")
@login_required
def esporta():
    return jsonify(impostazioni=leggi_impostazioni(g.uid), campi=leggi_campi(g.uid), obiettivi=leggi_obiettivi(g.uid),
                   giorni=leggi_giorni(g.uid, "0000-00-00", "9999-99-99"))


# ---------- Amici ----------

def sono_amici(x, y):
    return db().execute("SELECT 1 FROM richieste WHERE stato='accettata' AND ((da=? AND a=?) OR (da=? AND a=?))",
                        (x, y, y, x)).fetchone() is not None


@app.get("/api/utenti")
@login_required
def cerca_utenti():
    q = text(request.args.get("q"), 80).lower()
    if len(q) < 2:
        return jsonify([])
    like = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    rows = db().execute(
        "SELECT id, nome FROM utenti WHERE id<>? AND (nome_lower LIKE ? ESCAPE '\\' OR nome_lower LIKE ? ESCAPE '\\') ORDER BY nome_lower LIMIT 10",
        (g.uid, like, "% " + like))
    return jsonify([dict(r) for r in rows])


@app.get("/api/richieste")
@login_required
def richieste():
    ric = db().execute("SELECT r.da AS id, u.nome, r.stato FROM richieste r JOIN utenti u ON u.id=r.da WHERE r.a=?", (g.uid,))
    inv = db().execute("SELECT r.a AS id, u.nome, r.stato FROM richieste r JOIN utenti u ON u.id=r.a WHERE r.da=?", (g.uid,))
    return jsonify(ricevute=[dict(r) for r in ric], inviate=[dict(r) for r in inv])


@app.post("/api/richieste")
@login_required
def invia_richiesta():
    try:
        a = int(body().get("a"))
    except (TypeError, ValueError):
        return err("Utente non valido")
    if a == g.uid or not db().execute("SELECT 1 FROM utenti WHERE id=?", (a,)).fetchone():
        return err("Utente non valido")
    # Se l'altra persona mi ha già scritto, accetto direttamente.
    inversa = db().execute("SELECT stato FROM richieste WHERE da=? AND a=?", (a, g.uid)).fetchone()
    if inversa:
        db().execute("UPDATE richieste SET stato='accettata', accettata=COALESCE(accettata, ?) WHERE da=? AND a=?", (now(), a, g.uid))
    else:
        db().execute("INSERT INTO richieste (da, a, stato, creata) VALUES (?,?,'in attesa',?) ON CONFLICT DO NOTHING", (g.uid, a, now()))
    db().commit()
    return jsonify(ok=True)


@app.post("/api/richieste/<int:da>/accetta")
@login_required
def accetta(da):
    cur = db().execute("UPDATE richieste SET stato='accettata', accettata=? WHERE da=? AND a=? AND stato='in attesa'", (now(), da, g.uid))
    db().commit()
    if not cur.rowcount:
        return err("Richiesta non trovata", 404)
    return jsonify(ok=True)


@app.delete("/api/richieste/<int:altro>")
@login_required
def togli(altro):
    # Rifiuta, annulla o toglie l'amicizia, in qualunque direzione.
    db().execute("DELETE FROM richieste WHERE (da=? AND a=?) OR (da=? AND a=?)", (g.uid, altro, altro, g.uid))
    db().commit()
    return jsonify(ok=True)


@app.get("/api/amici/<int:uid>")
@login_required
def amico(uid):
    if not sono_amici(g.uid, uid):
        return err("Non siete amici", 403)
    r = intervallo()
    if not r:
        return err("Intervallo non valido")
    u = db().execute("SELECT id, nome FROM utenti WHERE id=?", (uid,)).fetchone()
    return jsonify(utente=dict(u), campi=leggi_campi(uid), obiettivi=leggi_obiettivi(uid), giorni=leggi_giorni(uid, *r))


init_db()
app.config["SECRET_KEY"] = chiave_segreta()

if __name__ == "__main__":
    app.config["SESSION_COOKIE_SECURE"] = False
    porta = int(os.environ.get("PORT", 5000))
    # Con il reloader il file gira due volte: apri il browser solo nel processo principale
    if not os.environ.get("WERKZEUG_RUN_MAIN"):
        threading.Timer(1.0, webbrowser.open, args=(f"http://127.0.0.1:{porta}",)).start()
    app.run(debug=True, port=porta)
