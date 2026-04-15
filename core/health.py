"""
NoxHost — Health Monitor
Pinga cada servidor ativo periodicamente e emite evento nox:health para a UI.
"""
import time
import threading
import logging
from typing import Callable, Dict, Any

logger = logging.getLogger("NoxHost.health")

_monitors: Dict[int, threading.Thread] = {}
_stop_flags: Dict[int, bool] = {}


def start_monitor(port: int, emit_cb: Callable, interval: int = 30):
    """Inicia o monitor de saúde para uma porta."""
    stop_monitor(port)  # Para monitor anterior se existir
    _stop_flags[port] = False

    def _loop():
        # Primeiro ping: aguarda 3s para o servidor estar pronto
        time.sleep(3)
        while not _stop_flags.get(port, True):
            status, ms = _ping(port)
            try:
                emit_cb("nox:health", {
                    "port":   port,
                    "online": status < 500 and status != 0,
                    "status": status,
                    "ms":     ms,
                    "ts":     int(time.time()),
                })
            except Exception:
                pass
            for _ in range(interval * 10):  # Sleep em fatias de 100ms para responder ao stop
                if _stop_flags.get(port, True):
                    return
                time.sleep(0.1)

    t = threading.Thread(target=_loop, daemon=True, name=f"NoxHealth-{port}")
    _monitors[port] = t
    t.start()
    logger.debug(f"Monitor de saude iniciado para porta {port}")


def stop_monitor(port: int):
    """Para o monitor de saúde de uma porta."""
    _stop_flags[port] = True
    _monitors.pop(port, None)


def stop_all():
    for port in list(_monitors.keys()):
        stop_monitor(port)


def _ping(port: int):
    """Faz um GET simples em localhost:port e retorna (status, ms)."""
    try:
        import socket
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(3)
        t0 = time.time()
        s.connect(("127.0.0.1", port))
        # Envia um HEAD mínimo
        s.sendall(b"HEAD / HTTP/1.0\r\nHost: localhost\r\n\r\n")
        resp = s.recv(64).decode("utf-8", errors="ignore")
        ms = int((time.time() - t0) * 1000)
        s.close()
        # Extrai código HTTP
        if resp.startswith("HTTP/"):
            try:
                code = int(resp.split(" ")[1])
                return code, ms
            except Exception:
                pass
        return 200, ms  # Servidor respondeu algo
    except (ConnectionRefusedError, OSError):
        return 0, -1
    except Exception:
        return 0, -1
