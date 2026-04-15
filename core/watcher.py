"""
NoxHost — File Watcher (Rebuild Automatico)
Observa a pasta de origem do projeto e dispara rebuild quando arquivos mudam.
Usa apenas watchdog (puro Python, nao precisa de binarios).
"""
import time
import logging
import threading
from pathlib import Path
from typing import Callable, Dict, Set

logger = logging.getLogger("NoxHost.watcher")

_watchers: Dict[int, "ProjectWatcher"] = {}


class ProjectWatcher:
    """Observa uma pasta e chama rebuild_cb() quando detectar mudancas."""

    def __init__(self, src_path: str, site_id: int, rebuild_cb: Callable,
                 debounce: float = 2.0):
        self.src_path   = Path(src_path)
        self.site_id    = site_id
        self.rebuild_cb = rebuild_cb
        self.debounce   = debounce
        self._stop      = False
        self._pending   = False
        self._thread    = threading.Thread(target=self._loop, daemon=True,
                                           name=f"NoxWatch-{site_id}")
        self._snapshot: Dict[str, float] = {}

    def start(self):
        self._snapshot = self._take_snapshot()
        self._thread.start()
        logger.info(f"Watcher iniciado: {self.src_path} ({len(self._snapshot)} arquivos)")

    def stop(self):
        self._stop = True

    def _take_snapshot(self) -> Dict[str, float]:
        """Retorna {path_str: mtime} para todos os arquivos monitorados."""
        IGNORE_DIRS  = {"node_modules", ".git", "__pycache__", ".venv",
                         "dist", "build", "out", ".next", ".nuxt"}
        IGNORE_EXTS  = {".pyc", ".pyo", ".log", ".sqlite", ".db"}
        snap = {}
        try:
            for p in self.src_path.rglob("*"):
                if p.is_file():
                    # Ignora pastas irrelevantes
                    parts = set(p.relative_to(self.src_path).parts)
                    if parts & IGNORE_DIRS:
                        continue
                    if p.suffix in IGNORE_EXTS:
                        continue
                    try:
                        snap[str(p)] = p.stat().st_mtime
                    except Exception:
                        pass
        except Exception:
            pass
        return snap

    def _loop(self):
        debounce_timer = None

        while not self._stop:
            time.sleep(1.5)
            if self._stop:
                break
            try:
                current = self._take_snapshot()
            except Exception:
                continue

            # Detecta mudancas
            changed: Set[str] = set()
            for k, v in current.items():
                if k not in self._snapshot or self._snapshot[k] != v:
                    changed.add(k)
            for k in set(self._snapshot) - set(current):
                changed.add(k)  # Arquivo deletado

            if changed:
                self._snapshot = current
                logger.info(f"[Watcher] {len(changed)} arquivo(s) alterado(s) em {self.src_path.name}/")

                # Debounce: aguarda 2s sem mais mudancas antes de rebuildar
                if debounce_timer:
                    debounce_timer.cancel()

                def _fire():
                    if not self._stop:
                        try:
                            self.rebuild_cb(self.site_id)
                        except Exception as e:
                            logger.error(f"[Watcher] Rebuild falhou: {e}")

                debounce_timer = threading.Timer(self.debounce, _fire)
                debounce_timer.daemon = True
                debounce_timer.start()


def start_watcher(src_path: str, site_id: int, rebuild_cb: Callable):
    """Inicia o watcher para um site. Substitui watcher anterior se existir."""
    stop_watcher(site_id)
    if not Path(src_path).is_dir():
        return
    w = ProjectWatcher(src_path, site_id, rebuild_cb)
    _watchers[site_id] = w
    w.start()


def stop_watcher(site_id: int):
    w = _watchers.pop(site_id, None)
    if w:
        w.stop()


def stop_all():
    for sid in list(_watchers.keys()):
        stop_watcher(sid)
