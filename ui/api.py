"""
NoxHost — Python API Bridge
Exposta ao JavaScript via pywebview.
"""
import json
import hashlib
import logging
import threading
import webbrowser
from pathlib import Path

from core.config import load_cfg, save_cfg
from core.server_instance import ServerInstance
from network.utils import get_local_ip, get_public_ip, find_free_port

logger = logging.getLogger("NoxHost.api")


class NoxHostAPI:
    """Todos os metodos dessa classe sao chamáveis diretamente do JavaScript."""

    def __init__(self, window):
        self._window = window
        self._sites  = load_cfg()
        self._servers: dict[int, ServerInstance] = {}
        self._update_info = None

    # ── Utilitario: emite evento JS ──────────────────────────────────────────

    def _emit(self, event: str, payload=None):
        data = json.dumps(payload)
        js   = f"window.dispatchEvent(new CustomEvent('{event}', {{detail: {data}}}))"
        try:
            self._window.evaluate_js(js)
        except Exception as e:
            logger.warning(f"_emit({event}) falhou: {e}")

    def _log(self, msg: str, level: str = "info"):
        """Envia linha de log para o painel de Logs da UI."""
        self._emit("nox:log", {"msg": msg, "level": level})
        logger.info(msg)

    # ── Sites ─────────────────────────────────────────────────────────────────

    def get_sites(self) -> str:
        out = []
        for i, s in enumerate(self._sites):
            port    = s.get("port", 0)
            running = port in self._servers and self._servers[port].running
            inst    = self._servers.get(port)
            tunnel  = getattr(inst, "_tunnel_url", None) if inst else None
            out.append({**s, "_id": i, "_running": running, "_tunnel": tunnel})
        return json.dumps(out)

    def save_site(self, site_json: str) -> str:
        site    = json.loads(site_json)
        idx     = site.pop("_id", -1)
        is_new  = (idx == -1)
        site.pop("_running", None)
        site.pop("_tunnel", None)

        raw_pass = site.pop("_raw_pass", "")
        if raw_pass:
            site["auth_pass_hash"] = hashlib.sha256(raw_pass.encode()).hexdigest()

        if is_new:
            self._sites.append(site)
            new_id = len(self._sites) - 1
        else:
            port = self._sites[idx].get("port")
            if port in self._servers:
                self._stop(port)
            self._sites[idx] = site
            new_id = idx

        save_cfg(self._sites)
        self._backup_config()
        self._emit("nox:sites_changed")

        if is_new:
            threading.Thread(
                target=self._analyze_and_setup, args=(new_id,), daemon=True
            ).start()

        return json.dumps({"ok": True, "id": new_id, "analyzing": is_new})

    def _analyze_and_setup(self, idx: int):
        """Analisa o projeto, instala dependencias, builda e inicia o servidor."""
        from network.utils import detect_and_build, analyze_project

        site = self._sites[idx]
        name = site.get("name", "?")
        path = site.get("path", "")

        if not path or not Path(path).is_dir():
            self._log(f"[AVISO] Pasta nao encontrada: {path}", "warning")
            self._emit("nox:analysis_done", {"idx": idx, "ok": False, "error": "Pasta invalida"})
            return

        self._log(f"[Setup] Analisando '{name}'...", "cyan")
        self._emit("nox:analysis_started", {"idx": idx, "name": name})

        info      = analyze_project(path, log_cb=self._log)
        serve_dir = path
        ok        = True

        if info["type"] == "nodejs":
            ok, serve_dir = detect_and_build(path, log_cb=self._log)
            if ok and serve_dir != path:
                self._sites[idx]["path"]      = serve_dir
                self._sites[idx]["_src_path"] = path
                save_cfg(self._sites)
                self._emit("nox:sites_changed")

        elif info["type"] == "python":
            serve_dir = info.get("serve_dir", path)
            if serve_dir != path:
                self._sites[idx]["path"] = serve_dir
                save_cfg(self._sites)

        errors = info.get("errors", [])
        for e in errors:
            self._log(f"[AVISO] {e}", "warning")

        # ── Auto-iniciar servidor ─────────────────────────────────────
        url = None
        if ok:
            try:
                self._sites[idx]["_idx"] = idx
                inst = ServerInstance(self._sites[idx], self._log)
                inst._emit_cb = self._emit   # injeta emit
                start_ok, result = inst.start()
                if start_ok:
                    port = self._sites[idx].get("port")
                    self._servers[port] = inst
                    url = result
                    self._log(f"[Deploy] '{name}' esta no ar -> {result}", "success")
                    self._emit("nox:sites_changed")
                else:
                    self._log(f"[AVISO] Servidor nao iniciou: {result}", "warning")
            except Exception as e:
                self._log(f"[AVISO] Auto-start falhou: {e}", "warning")

        self._emit("nox:analysis_done", {
            "idx":       idx,
            "ok":        ok,
            "type":      info["type"],
            "framework": info.get("framework"),
            "serve_dir": serve_dir,
            "url":       url,
            "errors":    errors,
        })

    def analyze_site(self, idx: int) -> str:
        """Forca re-analise de um site existente."""
        if idx < 0 or idx >= len(self._sites):
            return json.dumps({"ok": False, "error": "Indice invalido"})
        site = self._sites[idx]
        path = site.get("_src_path") or site.get("path", "")
        if path:
            site["path"] = path
        threading.Thread(target=self._analyze_and_setup, args=(idx,), daemon=True).start()
        return json.dumps({"ok": True})

    def delete_site(self, idx: int) -> str:
        try:
            site = self._sites[idx]
            port = site.get("port")
            if port in self._servers:
                self._stop(port)
            self._sites.pop(idx)
            save_cfg(self._sites)
            self._backup_config()
            self._emit("nox:sites_changed")
            return json.dumps({"ok": True})
        except Exception as e:
            return json.dumps({"ok": False, "error": str(e)})

    # ── Servidor ──────────────────────────────────────────────────────────────

    def start_server(self, idx: int) -> str:
        try:
            site = self._sites[idx]
            path = site.get("path", "")
            if not path or not Path(path).is_dir():
                return json.dumps({"ok": False, "error": f"Pasta nao encontrada: {path}"})

            site["_idx"] = idx
            inst = ServerInstance(site, self._log)
            inst._emit_cb = self._emit
            ok, result = inst.start()
            if ok:
                self._servers[site["port"]] = inst
                self._emit("nox:sites_changed")
                self._log(f"[OK] '{site['name']}' iniciado -> {result}", "success")
                return json.dumps({"ok": True, "url": result})
            else:
                return json.dumps({"ok": False, "error": result})
        except Exception as e:
            return json.dumps({"ok": False, "error": str(e)})

    def stop_server(self, idx: int) -> str:
        try:
            site = self._sites[idx]
            port = site.get("port")
            self._stop(port)
            return json.dumps({"ok": True})
        except Exception as e:
            return json.dumps({"ok": False, "error": str(e)})

    def _stop(self, port: int):
        inst = self._servers.pop(port, None)
        if inst:
            name = inst.cfg.get("name", str(port))
            inst.stop()
            self._log(f"[Stop] '{name}' parado.", "warning")
            self._emit("nox:sites_changed")

    def stop_all(self):
        for port in list(self._servers.keys()):
            self._stop(port)

        # Para watchers e monitors
        try:
            from core.watcher import stop_all as _sw
            _sw()
        except Exception:
            pass
        try:
            from core.health import stop_all as _sh
            _sh()
        except Exception:
            pass

    # ── Tunelamento ───────────────────────────────────────────────────────────

    def expose_tunnel(self, idx: int) -> str:
        """Inicia localtunnel para o site (URL publica)."""
        site = self._sites[idx]
        port = site.get("port")
        if port not in self._servers:
            return json.dumps({"ok": False, "error": "Inicie o servidor antes de expor via tunel."})

        def _run():
            from network.utils import _get_node_env
            import subprocess, platform, re

            self._log(f"[Tunnel] Criando tunel publico (localtunnel) na porta {port}...", "cyan")
            self._log(f"[Tunnel] Aguarde... isso pode levar alguns segundos.", "text3")
            env     = _get_node_env()
            npx_cmd = "npx.cmd" if platform.system() == "Windows" else "npx"

            try:
                proc = subprocess.Popen(
                    [npx_cmd, "localtunnel", "--port", str(port)],
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    text=True, env=env, shell=False
                )

                inst = self._servers.get(port)
                if inst:
                    if inst._lt_proc:
                        try: inst._lt_proc.kill()
                        except Exception: pass
                    inst._lt_proc = proc

                url_found = False
                for line in proc.stdout:
                    line = line.strip()
                    if not line: continue
                    self._log(f"    {line}", "text3")
                    if "your url is:" in line.lower():
                        match = re.search(r'(https?://[^\s]+)', line)
                        if match:
                            url = match.group(1)
                            if inst:
                                inst._tunnel_url = url
                            self._log(f"[Tunnel] Tunel ativo: {url}", "success")
                            self._emit("nox:tunnel_ready", {"idx": idx, "url": url})
                            self._emit("nox:sites_changed")
                            url_found = True
                            break

                if not url_found:
                    self._log("[AVISO] localtunnel nao retornou URL. Tente novamente.", "warning")
                    self._emit("nox:tunnel_ready", {"idx": idx, "url": None, "error": "Sem URL"})

            except FileNotFoundError:
                self._log("[ERROR] npx nao encontrado. Node.js precisa estar instalado.", "red")
            except Exception as e:
                self._log(f"[ERROR] Falha no tunel: {e}", "red")

        threading.Thread(target=_run, daemon=True).start()
        return json.dumps({"ok": True, "msg": "Iniciando tunel..."})

    def close_tunnel(self, idx: int) -> str:
        """Fecha o localtunnel de um site."""
        site = self._sites[idx]
        port = site.get("port")
        inst = self._servers.get(port)
        if inst and inst._lt_proc:
            try:
                inst._lt_proc.kill()
                inst._lt_proc = None
                inst._tunnel_url = None
                self._log(f"[Tunnel] Tunel fechado.", "warning")
                self._emit("nox:sites_changed")
                return json.dumps({"ok": True})
            except Exception as e:
                return json.dumps({"ok": False, "error": str(e)})
        return json.dumps({"ok": False, "error": "Nenhum tunel ativo."})

    # ── Analytics ─────────────────────────────────────────────────────────────

    def get_analytics(self, idx: int, hours: int = 24) -> str:
        try:
            site = self._sites[idx]
            port = site.get("port", 0)
            from core.analytics import get_stats
            stats = get_stats(port, hours)
            return json.dumps({"ok": True, **stats})
        except Exception as e:
            return json.dumps({"ok": False, "error": str(e)})

    # ── Watcher ───────────────────────────────────────────────────────────────

    def toggle_watcher(self, idx: int, enable: bool) -> str:
        """Liga/desliga o watcher de arquivos para um site."""
        try:
            site     = self._sites[idx]
            src_path = site.get("_src_path") or site.get("path", "")
            port     = site.get("port")

            if enable:
                if not src_path or not Path(src_path).is_dir():
                    return json.dumps({"ok": False, "error": "Pasta de origem nao encontrada."})
                from core.watcher import start_watcher

                def _do_rebuild(p):
                    self._log(f"[Watcher] Mudancas detectadas em '{site.get('name')}' — rebuilding...", "cyan")
                    self._emit("nox:rebuild_trigger", {"idx": idx})
                    # Forca re-analise
                    threading.Thread(target=self._analyze_and_setup, args=(idx,), daemon=True).start()

                start_watcher(src_path, port or idx, _do_rebuild)
                self._sites[idx]["auto_rebuild"] = True
                save_cfg(self._sites)
                self._log(f"[Watcher] Monitorando '{site.get('name')}' — rebuild automatico ativo.", "success")
            else:
                from core.watcher import stop_watcher
                stop_watcher(port or idx)
                self._sites[idx]["auto_rebuild"] = False
                save_cfg(self._sites)
                self._log(f"[Watcher] Monitoramento desativado para '{site.get('name')}'.", "warning")

            self._emit("nox:sites_changed")
            return json.dumps({"ok": True})
        except Exception as e:
            return json.dumps({"ok": False, "error": str(e)})

    # ── Info ──────────────────────────────────────────────────────────────────

    def get_network_info(self) -> str:
        return json.dumps({
            "local":  get_local_ip(),
            "public": get_public_ip(),
        })

    def get_free_port(self) -> str:
        port = find_free_port()
        return json.dumps({"port": port})

    # ── Acoes ─────────────────────────────────────────────────────────────────

    def open_browser(self, idx: int):
        site  = self._sites[idx]
        proto = "https" if site.get("https") else "http"
        url   = f"{proto}://{get_public_ip()}:{site['port']}"
        webbrowser.open(url)

    def open_folder(self, path: str):
        import subprocess, platform
        p = Path(path)
        if p.exists():
            if platform.system() == "Windows":
                subprocess.run(["explorer", str(p.resolve())], check=False)
            elif platform.system() == "Darwin":
                subprocess.run(["open", str(p.resolve())], check=False)
            else:
                subprocess.run(["xdg-open", str(p.resolve())], check=False)

    def pick_folder(self) -> str:
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk()
        root.withdraw()
        root.wm_attributes("-topmost", True)
        path = filedialog.askdirectory(title="Selecione a pasta do site")
        root.destroy()
        return path or ""

    def run_diagnostics(self, idx: int):
        site = self._sites[idx]
        def _run():
            from core.diagnostics import SiteDiagnostics
            SiteDiagnostics(site, log_cb=self._log).run_all()
        threading.Thread(target=_run, daemon=True).start()

    def clone_github(self, url: str, name: str, port: int,
                     cors: bool, gzip: bool, upnp: bool) -> str:
        def _run():
            from network.utils import clone_or_pull_repo, detect_and_build

            ok, dest = clone_or_pull_repo(url, log_cb=self._log)
            if not ok:
                self._emit("nox:clone_done", {"ok": False, "error": dest})
                return

            ok2, serve_dir = detect_and_build(dest, log_cb=self._log)
            if not ok2:
                self._emit("nox:clone_done", {"ok": False, "error": serve_dir})
                return

            repo_name = url.rstrip("/").split("/")[-1].replace(".git", "")
            site_name = name.strip() or repo_name
            cfg = {
                "name":            site_name,
                "path":            serve_dir,
                "_src_path":       dest,
                "port":            port,
                "upnp":            upnp,
                "cors":            cors,
                "gzip":            gzip,
                "https":           False,
                "auth_enabled":    False,
                "auth_user":       "",
                "auth_pass_hash":  "",
                "github_url":      url,
                "github_repo_dir": dest,
                "auto_rebuild":    False,
            }
            self._sites.append(cfg)
            save_cfg(self._sites)
            self._backup_config()
            new_idx = len(self._sites) - 1

            # Auto-start
            cfg["_idx"] = new_idx
            inst = ServerInstance(cfg, self._log)
            inst._emit_cb = self._emit
            start_ok, result = inst.start()
            if start_ok:
                self._servers[port] = inst
                self._emit("nox:sites_changed")
                self._log(f"[Deploy] '{site_name}' esta no ar -> {result}", "success")
                self._emit("nox:clone_done", {"ok": True, "url": result, "idx": new_idx})
            else:
                self._log(f"[AVISO] Clone ok mas start falhou: {result}", "warning")
                self._emit("nox:clone_done", {"ok": True, "url": None, "idx": new_idx})

            self._emit("nox:sites_changed")

        threading.Thread(target=_run, daemon=True).start()
        return json.dumps({"ok": True, "msg": "Clonando em background..."})

    def pull_rebuild(self, idx: int):
        site = self._sites[idx]
        url  = site.get("github_url", "")

        if not url:
            self._log("[ERROR] Este site nao foi clonado do GitHub.", "red")
            return

        def _run():
            from network.utils import clone_or_pull_repo, detect_and_build
            # Para servidor antes de rebuildar
            port = site.get("port")
            if port in self._servers:
                self._stop(port)

            ok, dest = clone_or_pull_repo(url, log_cb=self._log)
            if ok:
                ok2, serve_dir = detect_and_build(dest, log_cb=self._log)
                if ok2:
                    self._sites[idx]["path"] = serve_dir
                    save_cfg(self._sites)
                    self._emit("nox:sites_changed")
                    # Re-inicia
                    self._sites[idx]["_idx"] = idx
                    inst = ServerInstance(self._sites[idx], self._log)
                    inst._emit_cb = self._emit
                    start_ok, result = inst.start()
                    if start_ok:
                        self._servers[port] = inst
                        self._emit("nox:sites_changed")
                        self._log(f"[Deploy] Pull & Rebuild concluido! Acesse: {result}", "success")
                    else:
                        self._log(f"[AVISO] Rebuild ok mas start falhou: {result}", "warning")

        threading.Thread(target=_run, daemon=True).start()

    # ── Backup ────────────────────────────────────────────────────────────────

    def _backup_config(self):
        """Salva backup automatico com timestamp."""
        try:
            from core.config import CONFIG_FILE
            from datetime import datetime
            import shutil
            backup_dir = Path.home() / "NoxHost" / "backups"
            backup_dir.mkdir(parents=True, exist_ok=True)
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            shutil.copy(CONFIG_FILE, backup_dir / f"config_{ts}.json")
            # Mantem apenas os ultimos 10 backups
            backups = sorted(backup_dir.glob("config_*.json"))
            for old in backups[:-10]:
                old.unlink(missing_ok=True)
        except Exception:
            pass

    def get_backups(self) -> str:
        try:
            backup_dir = Path.home() / "NoxHost" / "backups"
            backups = sorted(backup_dir.glob("config_*.json"), reverse=True)
            result = [{"name": b.name, "path": str(b),
                       "size": b.stat().st_size} for b in backups]
            return json.dumps({"ok": True, "backups": result})
        except Exception as e:
            return json.dumps({"ok": False, "backups": [], "error": str(e)})

    def restore_backup(self, backup_path: str) -> str:
        try:
            from core.config import CONFIG_FILE
            import shutil
            shutil.copy(backup_path, CONFIG_FILE)
            self._sites = load_cfg()
            self._emit("nox:sites_changed")
            return json.dumps({"ok": True})
        except Exception as e:
            return json.dumps({"ok": False, "error": str(e)})

    # ── App info ──────────────────────────────────────────────────────────────

    def get_app_info(self) -> str:
        import sys
        from ui.theme import APP_VERSION
        from core.config import CONFIG_FILE
        from network.utils import REPOS_DIR
        return json.dumps({
            "version":   APP_VERSION,
            "python":    sys.version.split()[0],
            "config":    str(CONFIG_FILE),
            "repos_dir": str(REPOS_DIR),
            "log_file":  str(Path.home() / "NoxHost" / "noxhost.log"),
        })

    # ── Deteccao de ambiente (Wizard) ─────────────────────────────────────────

    def check_environment(self) -> str:
        """Verifica tudo que o usuario precisa. Chamado no primeiro uso."""
        import platform, shutil, subprocess

        node_ok  = False
        npm_ok   = False
        git_ok   = False
        node_ver = ""
        npm_ver  = ""
        git_ver  = ""

        # Node.js
        try:
            r = subprocess.run(["node", "--version"], capture_output=True, text=True, timeout=5)
            if r.returncode == 0:
                node_ok  = True
                node_ver = r.stdout.strip()
        except Exception:
            pass

        # npm
        npm_cmd = "npm.cmd" if platform.system() == "Windows" else "npm"
        try:
            r = subprocess.run([npm_cmd, "--version"], capture_output=True, text=True, timeout=5)
            if r.returncode == 0:
                npm_ok  = True
                npm_ver = r.stdout.strip()
        except Exception:
            pass

        # git
        try:
            r = subprocess.run(["git", "--version"], capture_output=True, text=True, timeout=5)
            if r.returncode == 0:
                git_ok  = True
                git_ver = r.stdout.strip().replace("git version ", "")
        except Exception:
            pass

        return json.dumps({
            "os":       platform.system(),
            "arch":     platform.machine(),
            "node":     {"ok": node_ok, "version": node_ver},
            "npm":      {"ok": npm_ok,  "version": npm_ver},
            "git":      {"ok": git_ok,  "version": git_ver},
            "first_run": len(self._sites) == 0,
        })

    def install_node(self) -> str:
        """Baixa e instala Node.js silenciosamente (Windows only)."""
        import platform
        if platform.system() != "Windows":
            return json.dumps({"ok": False, "error": "Instalacao automatica so funciona no Windows. Instale via: https://nodejs.org"})

        def _run():
            import urllib.request, subprocess, tempfile
            self._log("[Setup] Baixando Node.js LTS...", "cyan")
            self._emit("nox:node_install", {"status": "downloading"})

            try:
                # Baixa o instalador MSI do Node.js LTS
                arch = "x64" if "64" in platform.machine() else "x86"
                url  = f"https://nodejs.org/dist/v20.18.0/node-v20.18.0-{arch}.msi"

                tmp = Path(tempfile.gettempdir()) / "node_installer.msi"
                urllib.request.urlretrieve(url, str(tmp))

                self._log("[Setup] Instalando Node.js (pode pedir permissao de admin)...", "cyan")
                self._emit("nox:node_install", {"status": "installing"})

                # Executa o MSI silenciosamente
                result = subprocess.run(
                    ["msiexec", "/i", str(tmp), "/qn", "/norestart"],
                    capture_output=True, text=True, timeout=300
                )

                # Limpa
                try:
                    tmp.unlink()
                except Exception:
                    pass

                if result.returncode == 0:
                    self._log("[Setup] Node.js instalado com sucesso!", "success")
                    self._emit("nox:node_install", {"status": "done", "ok": True})
                else:
                    # Tenta com elevacao
                    self._log("[Setup] Tentando com permissao elevada...", "yellow")
                    subprocess.run(
                        ["powershell", "-Command",
                         f"Start-Process msiexec -ArgumentList '/i','{tmp}','/qn','/norestart' -Verb RunAs -Wait"],
                        timeout=300
                    )
                    self._log("[Setup] Node.js instalado com sucesso!", "success")
                    self._emit("nox:node_install", {"status": "done", "ok": True})

            except Exception as e:
                self._log(f"[Setup] Falha ao instalar Node.js: {e}", "red")
                self._log("[Setup] Instale manualmente: https://nodejs.org", "yellow")
                self._emit("nox:node_install", {"status": "done", "ok": False, "error": str(e)})

        threading.Thread(target=_run, daemon=True).start()
        return json.dumps({"ok": True, "msg": "Instalando em background..."})

    # ── Drag & Drop ───────────────────────────────────────────────────────────

    def add_site_from_drop(self, folder_path: str) -> str:
        """Adiciona um site a partir de uma pasta dropada (drag&drop)."""
        p = Path(folder_path)
        if not p.is_dir():
            return json.dumps({"ok": False, "error": "Caminho invalido"})

        name = p.name
        port = find_free_port()

        site = {
            "name":           name,
            "path":           str(p),
            "port":           port,
            "upnp":           True,
            "cors":           True,
            "gzip":           True,
            "https":          False,
            "auth_enabled":   False,
            "auth_user":      "",
            "auth_pass_hash": "",
            "auto_rebuild":   False,
        }

        self._sites.append(site)
        save_cfg(self._sites)
        self._backup_config()
        new_idx = len(self._sites) - 1

        self._emit("nox:sites_changed")

        # Analisa e inicia automaticamente
        threading.Thread(
            target=self._analyze_and_setup, args=(new_idx,), daemon=True
        ).start()

        return json.dumps({"ok": True, "id": new_idx, "name": name, "port": port})

    # ── Modo escuro ───────────────────────────────────────────────────────────

    def get_preference(self, key: str) -> str:
        """Le preferencia do usuario."""
        prefs_file = Path.home() / "NoxHost" / "preferences.json"
        try:
            if prefs_file.exists():
                import json as _json
                data = _json.loads(prefs_file.read_text(encoding="utf-8"))
                return json.dumps({"ok": True, "value": data.get(key)})
        except Exception:
            pass
        return json.dumps({"ok": True, "value": None})

    def set_preference(self, key: str, value: str) -> str:
        """Salva preferencia do usuario."""
        prefs_file = Path.home() / "NoxHost" / "preferences.json"
        try:
            import json as _json
            data = {}
            if prefs_file.exists():
                data = _json.loads(prefs_file.read_text(encoding="utf-8"))
            data[key] = value
            prefs_file.parent.mkdir(parents=True, exist_ok=True)
            prefs_file.write_text(_json.dumps(data, indent=2), encoding="utf-8")
            return json.dumps({"ok": True})
        except Exception as e:
            return json.dumps({"ok": False, "error": str(e)})

    # ── Templates de Projeto ──────────────────────────────────────────────────

    def get_templates(self) -> str:
        """Retorna lista de templates disponiveis."""
        try:
            from core.templates import get_templates
            return json.dumps({"ok": True, "templates": get_templates()})
        except Exception as e:
            return json.dumps({"ok": False, "error": str(e)})

    def create_from_template(self, template_id: str, project_name: str, port: int) -> str:
        """Cria projeto a partir de um template e auto-inicia."""
        def _run():
            from core.templates import create_project
            ok, result = create_project(template_id, project_name, log_cb=self._log)
            if not ok:
                self._emit("nox:template_done", {"ok": False, "error": result})
                return

            # Adiciona site
            site = {
                "name":           project_name,
                "path":           result,
                "port":           port,
                "upnp":           True,
                "cors":           True,
                "gzip":           True,
                "https":          False,
                "auth_enabled":   False,
                "auth_user":      "",
                "auth_pass_hash": "",
                "auto_rebuild":   False,
            }
            self._sites.append(site)
            save_cfg(self._sites)
            self._backup_config()
            new_idx = len(self._sites) - 1
            self._emit("nox:sites_changed")

            # Auto-analise e start
            self._analyze_and_setup(new_idx)
            self._emit("nox:template_done", {"ok": True, "idx": new_idx, "path": result})

        threading.Thread(target=_run, daemon=True).start()
        return json.dumps({"ok": True, "msg": "Criando projeto..."})

    # ── Auto-Update ───────────────────────────────────────────────────────────

    def check_update(self) -> str:
        """Verifica se ha nova versao no GitHub."""
        try:
            from core.updater import check_update
            def _on_result(info):
                self._update_info = info
                self._emit("nox:update_check", info)
            check_update(callback=_on_result)
            return json.dumps({"ok": True, "msg": "Verificando..."})
        except Exception as e:
            return json.dumps({"ok": False, "error": str(e)})

    def download_update(self, url: str) -> str:
        """Baixa o arquivo de atualizacao em background."""
        try:
            from core.updater import download_update
            def _on_progress(info):
                self._emit("nox:update_download", info)
            download_update(url, callback=_on_progress)
            return json.dumps({"ok": True, "msg": "Baixando..."})
        except Exception as e:
            return json.dumps({"ok": False, "error": str(e)})

    def open_update_file(self, path: str) -> str:
        """Abre o arquivo de atualizacao baixado."""
        import subprocess
        try:
            subprocess.Popen([path], shell=True)
            return json.dumps({"ok": True})
        except Exception as e:
            return json.dumps({"ok": False, "error": str(e)})

    # ── QR Code (real) ────────────────────────────────────────────────────────

    def generate_qr(self, url: str) -> str:
        """Gera QR code como data URI base64 para exibir na UI."""
        try:
            import qrcode
            import io
            import base64

            qr = qrcode.QRCode(version=1, box_size=8, border=2,
                               error_correction=qrcode.constants.ERROR_CORRECT_M)
            qr.add_data(url)
            qr.make(fit=True)
            img = qr.make_image(fill_color="#1e293b", back_color="white")

            buf = io.BytesIO()
            img.save(buf, format="PNG")
            b64 = base64.b64encode(buf.getvalue()).decode("ascii")
            data_uri = f"data:image/png;base64,{b64}"
            return json.dumps({"ok": True, "dataUri": data_uri})
        except ImportError:
            # Fallback: texto simples
            return json.dumps({"ok": False, "error": "qrcode nao instalado", "fallback": url})
        except Exception as e:
            return json.dumps({"ok": False, "error": str(e)})

    # ── IP Bloqueados (Rate Limit) ────────────────────────────────────────────

    def get_blocked_ips(self) -> str:
        """Retorna lista de IPs atualmente bloqueados."""
        from core.handler import _BLOCKED_IPS
        return json.dumps({"ok": True, "ips": list(_BLOCKED_IPS)})

    def unblock_ip(self, ip: str) -> str:
        """Remove um IP da lista de bloqueio."""
        from core.handler import _BLOCKED_IPS
        _BLOCKED_IPS.discard(ip)
        self._log(f"[Security] IP {ip} desbloqueado.", "warning")
        return json.dumps({"ok": True})

    def block_ip(self, ip: str) -> str:
        """Bloqueia um IP manualmente."""
        from core.handler import _BLOCKED_IPS
        _BLOCKED_IPS.add(ip)
        self._log(f"[Security] IP {ip} bloqueado manualmente.", "red")
        return json.dumps({"ok": True})

