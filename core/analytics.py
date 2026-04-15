"""
NoxHost — Analytics Engine
Registra requisições HTTP em SQLite local. Zero configuração, zero dependências externas.
"""
import sqlite3
import time
import threading
from pathlib import Path
from datetime import datetime, timedelta
from typing import List, Dict, Any

DB_PATH = Path.home() / "NoxHost" / "analytics.db"
_lock   = threading.Lock()


def _get_conn() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Cria as tabelas se nao existirem."""
    with _lock:
        conn = _get_conn()
        conn.execute("""
            CREATE TABLE IF NOT EXISTS requests (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                ts         REAL    NOT NULL,
                port       INTEGER NOT NULL,
                ip         TEXT    NOT NULL,
                method     TEXT    NOT NULL,
                path       TEXT    NOT NULL,
                status     INTEGER NOT NULL,
                bytes_sent INTEGER NOT NULL DEFAULT 0,
                ms         INTEGER NOT NULL DEFAULT 0
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_ts   ON requests(ts)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_port ON requests(port)")
        conn.commit()
        conn.close()


def record(port: int, ip: str, method: str, path: str,
           status: int, bytes_sent: int = 0, ms: int = 0):
    """Registra uma requisição. Chamado do handler."""
    try:
        with _lock:
            conn = _get_conn()
            conn.execute(
                "INSERT INTO requests (ts,port,ip,method,path,status,bytes_sent,ms) "
                "VALUES (?,?,?,?,?,?,?,?)",
                (time.time(), port, ip, method, path, status, bytes_sent, ms)
            )
            conn.commit()
            conn.close()
    except Exception:
        pass  # Nunca trava o servidor por causa do analytics


def get_stats(port: int, hours: int = 24) -> Dict[str, Any]:
    """Retorna estatísticas de um site nas últimas N horas."""
    since = time.time() - hours * 3600
    try:
        with _lock:
            conn = _get_conn()

            total = conn.execute(
                "SELECT COUNT(*) FROM requests WHERE port=? AND ts>=?",
                (port, since)
            ).fetchone()[0]

            status_rows = conn.execute(
                "SELECT status, COUNT(*) as n FROM requests WHERE port=? AND ts>=? "
                "GROUP BY status ORDER BY n DESC",
                (port, since)
            ).fetchall()

            top_paths = conn.execute(
                "SELECT path, COUNT(*) as n FROM requests WHERE port=? AND ts>=? "
                "GROUP BY path ORDER BY n DESC LIMIT 10",
                (port, since)
            ).fetchall()

            top_ips = conn.execute(
                "SELECT ip, COUNT(*) as n FROM requests WHERE port=? AND ts>=? "
                "GROUP BY ip ORDER BY n DESC LIMIT 5",
                (port, since)
            ).fetchall()

            avg_ms = conn.execute(
                "SELECT AVG(ms) FROM requests WHERE port=? AND ts>=? AND status<500",
                (port, since)
            ).fetchone()[0]

            # Distribuição por hora (últimas 24h)
            hourly = []
            now = time.time()
            for h in range(hours - 1, -1, -1):
                t_start = now - (h + 1) * 3600
                t_end   = now - h * 3600
                n = conn.execute(
                    "SELECT COUNT(*) FROM requests WHERE port=? AND ts>=? AND ts<?",
                    (port, t_start, t_end)
                ).fetchone()[0]
                label = datetime.fromtimestamp(t_end).strftime("%H:00")
                hourly.append({"h": label, "n": n})

            conn.close()

        return {
            "total":    total,
            "avg_ms":   round(avg_ms or 0, 1),
            "statuses": [dict(r) for r in status_rows],
            "paths":    [dict(r) for r in top_paths],
            "ips":      [dict(r) for r in top_ips],
            "hourly":   hourly,
        }
    except Exception as e:
        return {"total": 0, "avg_ms": 0, "statuses": [], "paths": [], "ips": [], "hourly": []}


def prune(days: int = 30):
    """Remove registros mais antigos que N dias. Chamado no startup."""
    cutoff = time.time() - days * 86400
    try:
        with _lock:
            conn = _get_conn()
            conn.execute("DELETE FROM requests WHERE ts<?", (cutoff,))
            conn.commit()
            conn.close()
    except Exception:
        pass


# Inicializa automaticamente ao importar
init_db()
prune()
