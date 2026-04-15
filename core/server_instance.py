import logging
import threading
import time
import ssl
from http.server import HTTPServer
from typing import Optional, Tuple

from core.handler import SiteHandler
from network.utils import ensure_port, get_local_ip, get_public_ip

logger = logging.getLogger("NoxHost.server")


class ServerInstance:
    """Gerencia uma instância individual de servidor HTTP/HTTPS.

    Cada site configurado no NoxHost cria uma ServerInstance que pode ser
    iniciada e parada independentemente. Usa serve_forever() para evitar
    polling e inclui:
      - Monitor de saude automatico
      - Watcher de arquivos (rebuild ao salvar)
      - Analytics de requisicoes (SQLite)
      - Suporte a webhook GitHub
    """

    def __init__(self, cfg: dict, log_cb=None):
        self.cfg    = cfg
        self.log_cb = log_cb
        self.httpd: Optional[HTTPServer] = None
        self._thread: Optional[threading.Thread] = None
        self.running       = False
        self.url           = ""
        self._upnp_mapped  = False
        self._lt_proc      = None  # localtunnel process

    def _log(self, msg: str, color: str = "default"):
        if self.log_cb:
            self.log_cb(msg, color)
        logger.info(msg)

    def start(self) -> Tuple[bool, str]:
        port  = int(self.cfg["port"])
        https = self.cfg.get("https", False)

        ok, err = ensure_port(port)
        if not ok:
            return False, err

        cfg_snap = dict(self.cfg)
        cb_snap  = self.log_cb

        class H(SiteHandler):
            site_cfg   = cfg_snap
            _log_cb    = staticmethod(cb_snap) if cb_snap else None
            # Webhook callback: sera sobrescrito abaixo apos criar inst
            _webhook_cb = None

        try:
            self.httpd = HTTPServer(("0.0.0.0", port), H)
            self.httpd.allow_reuse_address = True

            if https:
                from network.ssl_tools import gen_cert
                cert_f, key_f = gen_cert()
                ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                ctx.load_cert_chain(str(cert_f), str(key_f))
                self.httpd.socket = ctx.wrap_socket(
                    self.httpd.socket, server_side=True)

            self.running = True
            self._thread = threading.Thread(target=self._loop, daemon=True,
                                             name=f"NoxHost-{port}")
            self._thread.start()

            # ── UPnP ────────────────────────────────────────────────
            if self.cfg.get("upnp", True):
                self._log("[UPnP] Solicitando abertura de porta no roteador...", "text3")
                from network.utils import map_port_upnp
                success, msg = map_port_upnp(port)
                if success:
                    self._upnp_mapped = True
                    self._log(f"[UPnP] Porta {port} liberada!", "success")
                else:
                    self._log(f"[UPnP] Negado: {msg}", "yellow")
                    self._log(f"  → Solicite ao provedor: 'Libere minha porta {port} TCP.'", "yellow")

            proto    = "https" if https else "http"
            ip       = get_public_ip()
            self.url = f"{proto}://{ip}:{port}"

            # ── Monitor de saude ─────────────────────────────────────
            try:
                from core.health import start_monitor
                start_monitor(port, self._emit_health)
            except Exception as e:
                logger.debug(f"Monitor de saude nao iniciado: {e}")

            # ── Watcher (rebuild ao salvar) ──────────────────────────
            src_path = self.cfg.get("_src_path") or self.cfg.get("path", "")
            watch    = self.cfg.get("auto_rebuild", False)
            if watch and src_path:
                try:
                    from core.watcher import start_watcher
                    start_watcher(src_path, port, self._on_watch_rebuild)
                    self._log(f"[Watcher] Monitorando {src_path} para rebuild automatico.", "text3")
                except Exception as e:
                    logger.debug(f"Watcher nao iniciado: {e}")

            # ── Webhook do GitHub ────────────────────────────────────
            if self.cfg.get("github_url"):
                # Injeta o callback de webhook no handler via closure
                github_url = self.cfg["github_url"]
                log_cb_ref = self.log_cb
                site_idx   = self.cfg.get("_idx")

                def _webhook_rebuild():
                    if log_cb_ref:
                        log_cb_ref("[Webhook] Push GitHub detectado! Iniciando pull & rebuild...", "cyan")
                    # O api.py vai lidar com isso via nox:webhook_trigger
                    if self._emit_cb:
                        self._emit_cb("nox:webhook_trigger",
                                      {"port": port, "github_url": github_url})

                H._webhook_cb = staticmethod(_webhook_rebuild)
                self._log(f"[Webhook] Endpoint ativo: {self.url}/noxhost-webhook", "text3")

            # ── Diagnostico automatico ────────────────────────────────
            from core.diagnostics import run_diagnostics_async
            run_diagnostics_async(self.cfg, self.log_cb, delay=2.0)

            return True, self.url

        except Exception as e:
            self.running = False
            logger.error(f"Falha ao iniciar servidor na porta {port}: {e}", exc_info=True)
            return False, str(e)

    def _loop(self):
        """Loop principal usando serve_forever()."""
        try:
            if self.httpd:
                self.httpd.serve_forever(poll_interval=0.5)
        except Exception as e:
            if self.running:
                logger.error(f"Erro no loop do servidor: {e}", exc_info=True)

    def _emit_health(self, event: str, data: dict):
        """Callback chamado pelo monitor de saude."""
        if hasattr(self, "_emit_cb") and self._emit_cb:
            self._emit_cb(event, data)

    def _emit_cb(self, event: str, data: dict):
        """Sera sobrescrito pelo api.py apos criacao."""
        pass

    def _on_watch_rebuild(self, port: int):
        """Chamado pelo watcher quando arquivos mudam."""
        if self.log_cb:
            self.log_cb("[Watcher] Mudancas detectadas - iniciando rebuild...", "cyan")
        if hasattr(self, "_emit_cb"):
            self._emit_cb("nox:rebuild_trigger", {"port": port})

    def stop(self):
        self.running = False

        # Para localtunnel imediatamente
        if self._lt_proc:
            try:
                self._lt_proc.kill()  # SIGKILL — sem esperar
            except Exception:
                pass
            self._lt_proc = None

        # httpd.shutdown() pode bloquear se houver conexoes ativas.
        # Rodamos em thread com timeout para nao travar o shutdown do app.
        if self.httpd:
            httpd_ref = self.httpd
            def _do_shutdown():
                try:
                    httpd_ref.shutdown()
                    httpd_ref.server_close()
                except Exception:
                    pass
            t = threading.Thread(target=_do_shutdown, daemon=True)
            t.start()
            t.join(timeout=2.0)  # Aguarda no maximo 2s
            self.httpd = None

        # Para monitor de saude
        try:
            from core.health import stop_monitor
            stop_monitor(int(self.cfg["port"]))
        except Exception:
            pass

        # Para watcher
        try:
            from core.watcher import stop_watcher
            stop_watcher(int(self.cfg["port"]))
        except Exception:
            pass

        # Desfaz UPnP em background (pode ser lento)
        if self._upnp_mapped:
            port_ref = int(self.cfg["port"])
            def _unmap():
                try:
                    from network.utils import unmap_port_upnp
                    unmap_port_upnp(port_ref)
                except Exception:
                    pass
            threading.Thread(target=_unmap, daemon=True).start()
            self._upnp_mapped = False

        self._thread = None

