import sqlite3
from pathlib import Path

from flask import current_app, g

SCHEMA = """
CREATE TABLE IF NOT EXISTS customers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    wa_id TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL DEFAULT '',
    phone TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    wa_message_id TEXT UNIQUE,
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    direction TEXT NOT NULL CHECK(direction IN ('inbound', 'outbound')),
    body TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'non_classe',
    severity TEXT NOT NULL DEFAULT 'faible',
    is_issue INTEGER NOT NULL DEFAULT 0,
    product_ref TEXT NOT NULL DEFAULT '',
    received_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS tickets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    message_id INTEGER REFERENCES messages(id),
    product_ref TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL DEFAULT 'autre',
    severity TEXT NOT NULL DEFAULT 'moyenne',
    status TEXT NOT NULL DEFAULT 'ouvert'
        CHECK(status IN ('ouvert', 'en_cours', 'resolu')),
    summary TEXT NOT NULL,
    suggested_reply TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_messages_customer ON messages(customer_id);
CREATE INDEX IF NOT EXISTS idx_tickets_status ON tickets(status);
CREATE INDEX IF NOT EXISTS idx_tickets_customer ON tickets(customer_id);
"""


def get_db():
    if "whatsapp_db" not in g:
        path = Path(current_app.config["WHATSAPP_DB_PATH"])
        path.parent.mkdir(parents=True, exist_ok=True)
        # Une connexion par contexte Flask évite de la partager entre requêtes.
        connection = sqlite3.connect(path)
        connection.row_factory = sqlite3.Row
        # SQLite désactive les clés étrangères par défaut, il faut l'activer par connexion.
        connection.execute("PRAGMA foreign_keys = ON")
        g.whatsapp_db = connection
    return g.whatsapp_db


def close_db(_error=None):
    connection = g.pop("whatsapp_db", None)
    if connection is not None:
        connection.close()


def init_db():
    get_db().executescript(SCHEMA)
    get_db().commit()


def init_app(app):
    # Ferme la connexion de ce contexte à la fin de chaque requête.
    app.teardown_appcontext(close_db)
    with app.app_context():
        init_db()
