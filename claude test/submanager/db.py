import sqlite3
from datetime import date
from contextlib import contextmanager

DB_PATH = "submanager.db"


def init_db():
    with get_db() as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS utilisateurs (
                id       INTEGER PRIMARY KEY AUTOINCREMENT,
                nom      TEXT NOT NULL,
                contact  TEXT NOT NULL,
                statut   TEXT DEFAULT 'actif',
                created_at TEXT DEFAULT (date('now'))
            );
            CREATE TABLE IF NOT EXISTS familles (
                id                  INTEGER PRIMARY KEY AUTOINCREMENT,
                nom_groupe          TEXT NOT NULL,
                type_plateforme     TEXT NOT NULL,
                places_max          INTEGER NOT NULL DEFAULT 5,
                compte_gestionnaire TEXT
            );
            CREATE TABLE IF NOT EXISTS abonnements (
                id               INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id          INTEGER NOT NULL,
                famille_id       INTEGER NOT NULL,
                date_debut       TEXT NOT NULL,
                date_fin         TEXT NOT NULL,
                retrait_confirme INTEGER DEFAULT 0,
                FOREIGN KEY (user_id)    REFERENCES utilisateurs(id),
                FOREIGN KEY (famille_id) REFERENCES familles(id)
            );
        """)


@contextmanager
def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_statut(date_fin_str, retrait_confirme=0):
    if retrait_confirme:
        return "retire"
    today = date.today()
    fin = date.fromisoformat(date_fin_str)
    diff = (fin - today).days
    if diff >= 3:
        return "actif"
    elif 1 <= diff <= 2:
        return "relance"
    else:
        return "expire"
