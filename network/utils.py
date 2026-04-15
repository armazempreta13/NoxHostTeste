import os
import re
import json as _json
import socket
import platform
import subprocess
import threading
import time as _time
import logging
from pathlib import Path
from typing import List, Tuple, Optional, Callable

logger = logging.getLogger("NoxHost.network")

# ── UPnP ────────────────────────────────────────────────────────────────────

def map_port_upnp(port: int, proto: str = 'TCP') -> Tuple[bool, str]:
    try:
        import miniupnpc
        upnp = miniupnpc.UPnP()
        upnp.discoverdelay = 500
        ndevices = upnp.discover()
        if ndevices == 0:
            return False, "Nenhum roteador compativel com UPnP encontrado."
        upnp.selectigd()
        local_ip = get_local_ip()
        res = upnp.addportmapping(port, proto, local_ip, port, f'NoxHost_{port}', '')
        if res:
            return True, "Sucesso"
        return False, "O roteador bloqueou a requisicao de abertura (addportmapping fail)."
    except Exception as e:
        return False, f"Falha de API UPnP: {str(e)}."


def unmap_port_upnp(port: int, proto: str = 'TCP') -> bool:
    try:
        import miniupnpc
        upnp = miniupnpc.UPnP()
        upnp.discoverdelay = 200
        upnp.discover()
        upnp.selectigd()
        return upnp.deleteportmapping(port, proto)
    except Exception:
        return False

# ── IPs ──────────────────────────────────────────────────────────────────────

def get_public_ip() -> str:
    try:
        import requests as _req
        for url in ["https://api.ipify.org", "https://ifconfig.me/ip", "https://icanhazip.com"]:
            try:
                resp = _req.get(url, timeout=4)
                if resp.ok:
                    ip = resp.text.strip()
                    if ip: return ip
            except Exception:
                continue
    except ImportError:
        pass
    return get_local_ip()


def get_local_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.settimeout(1)
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"


def get_all_ips() -> List[str]:
    seen = set()
    primary = get_local_ip()
    if primary != "127.0.0.1":
        seen.add(primary)
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if not ip.startswith("127.") and ip not in seen:
                seen.add(ip)
    except Exception:
        pass
    pub = get_public_ip()
    if pub and pub not in seen and pub != "127.0.0.1":
        seen.add(f"{pub} (Publico)")
    return sorted(seen) or ["127.0.0.1"]

# ── Portas ────────────────────────────────────────────────────────────────────

def is_port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("0.0.0.0", port))
            return True
        except OSError:
            return False


def find_free_port(start: int = 8080) -> int:
    for p in range(start, start + 1000):
        if is_port_free(p):
            return p
    return start


def kill_port(port: int) -> bool:
    try:
        success = False
        if platform.system() == "Windows":
            r = subprocess.run(["netstat", "-ano"], capture_output=True, text=True)
            pids = set()
            for line in r.stdout.splitlines():
                if f":{port} " in line:
                    parts = line.strip().split()
                    if len(parts) >= 5:
                        pids.add(parts[-1])
            for pid in pids:
                if pid != "0":
                    subprocess.run(["taskkill", "/F", "/PID", pid], capture_output=True)
                    success = True
        else:
            r = subprocess.run(["lsof", "-ti", f"tcp:{port}"], capture_output=True, text=True)
            for pid in r.stdout.strip().splitlines():
                if pid.strip():
                    subprocess.run(["kill", "-9", pid.strip()], capture_output=True)
                    success = True
        return success
    except Exception as e:
        logger.warning(f"kill_port({port}) falhou: {e}")
    return False


def ensure_port(port: int) -> Tuple[bool, str]:
    if is_port_free(port):
        return True, ""
    kill_port(port)
    _time.sleep(0.5)
    if is_port_free(port):
        return True, f"(processo anterior na porta {port} encerrado)"
    alt = find_free_port(port + 1)
    return False, f"Porta {port} ocupada. Tente a porta {alt}."

# ── Git / Build ───────────────────────────────────────────────────────────────

REPOS_DIR = Path.home() / "NoxHost" / "repos"

LogCb = Optional[Callable[[str, str], None]]


def _divider(log_cb: LogCb):
    if log_cb: log_cb("-" * 56, "text3")


def _log(log_cb: LogCb, msg: str, color: str = "cyan"):
    if log_cb: log_cb(msg, color)
    logger.info(msg)


def _get_node_env() -> dict:
    """Retorna um ambiente com Node.js no PATH, mesmo quando pywebview nao herda o PATH completo."""
    env = os.environ.copy()

    # Verifica se npm ja funciona neste ambiente
    npm_cmd = "npm.cmd" if platform.system() == "Windows" else "npm"
    try:
        r = subprocess.run([npm_cmd, "--version"], capture_output=True, text=True, timeout=5, env=env)
        if r.returncode == 0:
            return env
    except Exception:
        pass

    # Locais comuns de instalacao do Node.js no Windows
    node_candidates = [
        r"C:\Program Files\nodejs",
        r"C:\Program Files (x86)\nodejs",
        os.path.expandvars(r"%APPDATA%\npm"),
        os.path.expandvars(r"%APPDATA%\nvm\current"),
        os.path.expandvars(r"%USERPROFILE%\AppData\Roaming\npm"),
        os.path.expandvars(r"%USERPROFILE%\.nvm\current"),
        os.path.expandvars(r"%NVM_HOME%"),
    ]

    # Verifica se ha pasta nvm com versoes instaladas
    nvm_root = os.path.expandvars(r"%USERPROFILE%\AppData\Roaming\nvm")
    if os.path.isdir(nvm_root):
        try:
            versions = sorted(
                [d for d in os.listdir(nvm_root) if d.startswith("v")],
                reverse=True
            )
            for v in versions:
                node_candidates.insert(0, os.path.join(nvm_root, v))
        except Exception:
            pass

    # Adiciona apenas os caminhos que existem
    extra = [p for p in node_candidates if p and os.path.isdir(p)]
    if extra:
        current = env.get("PATH", "")
        env["PATH"] = os.pathsep.join(extra) + os.pathsep + current
        logger.info(f"[Node] PATH ajustado com: {extra[:3]}")
    else:
        logger.warning("[Node] Node.js nao encontrado em nenhum caminho comum.")

    return env


# ── Limpeza de output ────────────────────────────────────────────────────────
_ANSI_RE = re.compile(r'\x1b\[[0-9;]*[mGKHFA-Z]|\x1b\[[0-9]+[a-zA-Z]|\r')

_GIT_PROGRESS_PREFIXES = (
    "Receiving objects:", "Resolving deltas:", "remote: Counting",
    "remote: Compressing", "remote: Enumerating", "remote: Total",
    "Unpacking objects:",
)

_NPM_SKIP_PREFIXES = (
    "npm warn", "npm notice", "(node:", "at LazyResult", "at async ",
    "at runPostCSS", "at compilePostCSS", "at compileCSS", "at transform",
    "at Object.handler",
)


def _clean(line: str) -> str:
    """Remove ANSI escape codes e carriage returns."""
    return _ANSI_RE.sub('', line).rstrip()


def _is_git_progress(line: str) -> bool:
    return any(line.startswith(p) for p in _GIT_PROGRESS_PREFIXES)


def _is_npm_noise(lo: str) -> bool:
    """Linhas pouco uteis do npm que nao precisam aparecer no log."""
    return any(lo.startswith(p) for p in _NPM_SKIP_PREFIXES)


def _stream_run(cmd: list, cwd: str, log_cb: LogCb, timeout: int = 600) -> Tuple[int, str]:
    """Executa um comando com streaming linha a linha para log_cb."""
    env = _get_node_env()
    env.setdefault("PYTHONUNBUFFERED", "1")
    env["npm_config_progress"] = "false"

    resolved_cmd = list(cmd)
    if platform.system() == "Windows" and resolved_cmd[0] == "npm":
        resolved_cmd[0] = "npm.cmd"

    try:
        proc = subprocess.Popen(
            resolved_cmd, cwd=cwd,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", errors="replace",
            env=env, shell=False
        )
    except FileNotFoundError:
        cmd_name = resolved_cmd[0]
        _log(log_cb, f"    [ERROR] '{cmd_name}' nao encontrado. Verifique se Node.js esta instalado.", "red")
        return 1, f"'{cmd_name}' nao encontrado no PATH."

    stderr_buf: list = []
    is_npm = resolved_cmd[0] in ("npm", "npm.cmd")

    def _read_stdout():
        _last_git = [None]   # usado para colapsar progresso do git
        for raw in proc.stdout:
            line = _clean(raw)
            if not line:
                continue
            if _is_git_progress(line):
                _last_git[0] = line   # acumula, so emite a ultima
                continue
            if _last_git[0]:
                if log_cb: log_cb(f"    {_last_git[0]}", "text3")
                _last_git[0] = None
            if is_npm and _is_npm_noise(line.lower()):
                continue
            if log_cb: log_cb(f"    {line}", "text3")
        if _last_git[0] and log_cb:
            log_cb(f"    {_last_git[0]}", "text3")

    def _read_stderr():
        _last_git = [None]
        for raw in proc.stderr:
            line = _clean(raw)
            if not line:
                continue
            stderr_buf.append(line)
            if _is_git_progress(line):
                _last_git[0] = line
                continue
            if _last_git[0]:
                if log_cb: log_cb(f"    {_last_git[0]}", "text3")
                _last_git[0] = None
            if is_npm and _is_npm_noise(line.lower()):
                continue
            lo = line.lower()
            if any(w in lo for w in ("error", "err!", "failed", "cannot", "unable")):
                color = "red"
            elif any(w in lo for w in ("warn", "warning", "deprecated")):
                color = "yellow"
            else:
                color = "text3"
            if log_cb: log_cb(f"    {line}", color)
        if _last_git[0] and log_cb:
            log_cb(f"    {_last_git[0]}", "text3")

    t1 = threading.Thread(target=_read_stdout, daemon=True)
    t2 = threading.Thread(target=_read_stderr, daemon=True)
    t1.start(); t2.start()

    try:
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        _log(log_cb, f"    [TIMEOUT] Timeout apos {timeout}s - processo encerrado.", "red")

    t1.join(timeout=5); t2.join(timeout=5)
    try: proc.stdout.close()
    except Exception: pass
    try: proc.stderr.close()
    except Exception: pass

    return proc.returncode, "\n".join(stderr_buf)


def analyze_project(project_dir: str, log_cb: LogCb = None) -> dict:
    """Analisa o tipo de projeto e retorna informacoes detalhadas."""
    root = Path(project_dir)

    result = {
        "type":       "unknown",
        "framework":  None,
        "has_build":  False,
        "build_cmd":  None,
        "build_dir":  "dist",
        "serve_dir":  str(root),
        "language":   None,
        "errors":     [],
    }

    _divider(log_cb)
    _log(log_cb, f"[Analise] Examinando projeto: {root.name}/", "cyan")
    _log(log_cb, f"[Analise] Caminho: {root}", "text3")

    try:
        root_files = [p.name for p in root.iterdir() if not p.name.startswith('.')]
        _log(log_cb, f"[Analise] Arquivos na raiz: {', '.join(root_files[:12])}", "text3")
    except Exception:
        pass

    # ── Node.js ───────────────────────────────────────────────────────────
    pkg_path = root / "package.json"
    if pkg_path.exists():
        result["language"] = "Node.js / JavaScript"
        result["type"]     = "nodejs"

        try:
            pkg = _json.loads(pkg_path.read_text(encoding="utf-8", errors="ignore"))
        except Exception:
            pkg = {}

        scripts  = pkg.get("scripts", {})
        deps     = {**pkg.get("dependencies", {}), **pkg.get("devDependencies", {})}
        dep_list = list(deps.keys())

        _log(log_cb, f"[Node.js] package.json - {len(dep_list)} dependencia(s)", "cyan")
        if pkg.get("description"):
            _log(log_cb, f"[Node.js] Descricao: {pkg['description']}", "text3")
        if pkg.get("version"):
            _log(log_cb, f"[Node.js] Versao do projeto: {pkg['version']}", "text3")

        fw_map = [
            (["next"],               "Next.js",           ["out", ".next"]),
            (["nuxt", "@nuxt"],      "Nuxt.js",           [".nuxt", "dist"]),
            (["gatsby"],             "Gatsby",             ["public"]),
            (["@remix-run"],         "Remix",              ["build"]),
            (["astro"],              "Astro",              ["dist"]),
            (["@sveltejs","svelte"], "Svelte/SvelteKit",   ["build", "dist"]),
            (["@angular"],           "Angular",            ["dist"]),
            (["solid-js"],           "Solid.js",           ["dist"]),
            (["vite", "@vitejs"],    "Vite",               ["dist"]),
            (["vue", "@vue"],        "Vue.js",             ["dist"]),
            (["react", "react-dom"], "React (CRA)",        ["build"]),
            (["express"],            "Express (Backend)",  []),
            (["fastify"],            "Fastify (Backend)",  []),
            (["koa"],                "Koa (Backend)",      []),
            (["hapi", "@hapi"],      "Hapi (Backend)",     []),
        ]

        fw_name, fw_out_dirs = None, ["dist"]
        for keys, name, out_dirs in fw_map:
            if any(any(k in d.lower() for d in dep_list) for k in keys):
                fw_name     = name
                fw_out_dirs = out_dirs if out_dirs else ["dist"]
                break

        if fw_name:
            result["framework"] = fw_name
            _log(log_cb, f"[Framework] {fw_name} detectado", "cyan")
            if "Backend" in fw_name:
                _log(log_cb, f"[AVISO] Este e um servidor Node.js, nao um site estatico!", "yellow")
                _log(log_cb, f"[AVISO] NoxHost serve arquivos estaticos. O backend nao sera executado.", "yellow")
                result["errors"].append(f"Projeto {fw_name} - backend nao sera iniciado automaticamente.")
        else:
            _log(log_cb, f"[Framework] Nao identificado (Node.js generico)", "text3")

        relevant = [d for d in dep_list if any(k in d.lower() for k in
                    ["react", "vue", "svelte", "next", "vite", "webpack", "rollup", "parcel",
                     "tailwind", "typescript", "ts", "scss", "sass", "postcss"])]
        if relevant:
            _log(log_cb, f"[Deps] Relevantes: {', '.join(relevant[:8])}", "text3")

        if scripts:
            _log(log_cb, f"[Scripts] Disponiveis: {', '.join(scripts.keys())}", "text3")

        for script_name in ["build", "build:prod", "build:production", "export", "generate"]:
            if script_name in scripts:
                result["has_build"] = True
                result["build_cmd"] = f"npm run {script_name}"
                result["build_dir"] = fw_out_dirs[0] if fw_out_dirs else "dist"
                _log(log_cb, f"[Build] Script: {result['build_cmd']}  ->  {scripts[script_name]}", "cyan")
                break

        if not result["has_build"]:
            _log(log_cb, f"[AVISO] Nenhum script de build encontrado.", "yellow")
            _log(log_cb, f"[AVISO] Scripts disponiveis: {', '.join(scripts.keys()) or '(nenhum)'}", "yellow")
            for d in fw_out_dirs or ["dist", "build", "out"]:
                if (root / d).is_dir():
                    _log(log_cb, f"[OK] Pasta de saida '{d}/' ja existe - usando diretamente.", "green")
                    result["build_dir"] = d
                    break

    # ── Python ────────────────────────────────────────────────────────────
    elif (root / "requirements.txt").exists() or (root / "pyproject.toml").exists() \
         or any(root.glob("app.py")) or any(root.glob("main.py")):
        result["type"]     = "python"
        result["language"] = "Python"

        req_path = root / "requirements.txt"
        has_flask = has_django = has_fastapi = False
        if req_path.exists():
            reqs = req_path.read_text(errors="ignore").lower()
            has_flask   = "flask"   in reqs
            has_django  = "django"  in reqs
            has_fastapi = "fastapi" in reqs

        fw = "Flask" if has_flask else "Django" if has_django else "FastAPI" if has_fastapi else "Python"
        result["framework"] = fw
        _log(log_cb, f"[Python] {fw} detectado", "cyan" if fw == "Python" else "yellow")

        if fw != "Python":
            _log(log_cb, f"[AVISO] {fw} e um backend Python - nao um site estatico.", "yellow")
            _log(log_cb, f"[AVISO] NoxHost serve apenas arquivos estaticos.", "yellow")
            result["errors"].append(f"Projeto {fw} - backend nao roda.")

        for candidate in ["static", "public", "dist", "build", "templates", "frontend/dist"]:
            p = root / candidate
            if p.is_dir() and (p / "index.html").exists():
                _log(log_cb, f"[OK] Pasta estatica encontrada: {candidate}/", "green")
                result["serve_dir"] = str(p)
                break
        else:
            _log(log_cb, f"[AVISO] Nenhuma pasta com index.html encontrada.", "yellow")

    # ── HTML estatico ─────────────────────────────────────────────────────
    elif (root / "index.html").exists():
        result["type"]      = "static"
        result["language"]  = "HTML/CSS/JS"
        result["has_build"] = False

        all_files  = list(root.rglob("*"))
        html_count = sum(1 for f in all_files if f.is_file() and f.suffix.lower() == ".html")
        css_count  = sum(1 for f in all_files if f.is_file() and f.suffix.lower() == ".css")
        js_count   = sum(1 for f in all_files if f.is_file() and f.suffix.lower() in (".js", ".mjs"))
        img_count  = sum(1 for f in all_files if f.is_file() and f.suffix.lower() in (".png",".jpg",".gif",".svg",".webp"))
        total_size = sum(f.stat().st_size for f in all_files if f.is_file())

        _log(log_cb, f"[Estatico] Site HTML puro - {html_count} HTML, {css_count} CSS, {js_count} JS, {img_count} imagens", "green")
        _log(log_cb, f"[Estatico] Tamanho total: {total_size/1024:.1f} KB", "text3")
        _log(log_cb, f"[OK] Nenhum build necessario - pronto para servir!", "green")

    else:
        _log(log_cb, f"[AVISO] Tipo de projeto nao reconhecido.", "yellow")
        _log(log_cb, f"[Dica] Certifique-se de que a pasta contem um index.html ou package.json.", "yellow")
        result["errors"].append("Tipo de projeto desconhecido.")

    _divider(log_cb)
    return result


def clone_or_pull_repo(url: str, log_cb: LogCb = None) -> Tuple[bool, str]:
    """Clona ou faz pull de um repositorio GitHub com output em tempo real."""
    REPOS_DIR.mkdir(parents=True, exist_ok=True)
    repo_name = url.rstrip("/").split("/")[-1].replace(".git", "")
    dest      = REPOS_DIR / repo_name

    _divider(log_cb)

    if dest.exists():
        _log(log_cb, f"[Git] Repositorio '{repo_name}' ja existe - atualizando...", "cyan")
        _log(log_cb, f"[Git] Pasta: {dest}", "text3")
        _log(log_cb, f"[Git] Executando: git pull", "text3")

        code, err = _stream_run(["git", "pull"], str(dest), log_cb, timeout=120)
        if code != 0:
            _log(log_cb, f"[ERROR] git pull falhou (codigo {code}).", "red")
            return False, f"git pull falhou:\n{err}"
        _log(log_cb, f"[OK] Pull concluido.", "green")
    else:
        _log(log_cb, f"[Git] Clonando: {url}", "cyan")
        _log(log_cb, f"[Git] Destino: {dest}", "text3")
        _log(log_cb, f"[Git] Executando: git clone --depth 1 ...", "text3")

        t0   = _time.time()
        code, err = _stream_run(
            ["git", "clone", "--depth", "1", "--progress", url, str(dest)],
            str(REPOS_DIR), log_cb, timeout=300
        )
        elapsed = _time.time() - t0

        if code != 0:
            _log(log_cb, f"[ERROR] git clone falhou (codigo {code}).", "red")
            return False, f"git clone falhou:\n{err}"

        try:
            files = list(dest.rglob("*"))
            total = sum(f.stat().st_size for f in files if f.is_file())
            _log(log_cb, f"[OK] Clone concluido em {elapsed:.1f}s - {len(files)} arquivos, {total/1_048_576:.1f} MB", "green")
        except Exception:
            _log(log_cb, f"[OK] Clone concluido em {elapsed:.1f}s", "green")

    return True, str(dest)


def detect_and_build(project_dir: str, log_cb: LogCb = None) -> Tuple[bool, str]:
    """Analisa, instala dependencias e faz build do projeto."""
    root = Path(project_dir)
    info = analyze_project(project_dir, log_cb)

    if info["type"] == "static":
        return True, str(root)

    if info["type"] == "python":
        serve = info.get("serve_dir", str(root))
        return True, serve

    if info["type"] != "nodejs":
        _log(log_cb, f"[AVISO] Tipo desconhecido - servindo raiz sem build.", "yellow")
        return True, str(root)

    # ── npm install ───────────────────────────────────────────────────────
    _divider(log_cb)
    _log(log_cb, f"[npm install] Instalando dependencias...", "cyan")

    try:
        pkg     = _json.loads((root / "package.json").read_text(encoding="utf-8", errors="ignore"))
        n_total = len({**pkg.get("dependencies",{}), **pkg.get("devDependencies",{})})
        _log(log_cb, f"[npm install] {n_total} dependencia(s) declarada(s)", "text3")
    except Exception:
        pass

    nm = root / "node_modules"
    if nm.is_dir():
        try:
            nm_count = len(list(nm.iterdir()))
            _log(log_cb, f"[npm install] node_modules/ ja existe ({nm_count} pacotes) - verificando...", "text3")
        except Exception:
            pass

    t0 = _time.time()
    _log(log_cb, f"[npm install] $ npm install --prefer-offline --no-fund --no-audit", "text3")

    code, err = _stream_run(
        ["npm", "install", "--prefer-offline", "--no-fund", "--no-audit"],
        str(root), log_cb, timeout=600
    )
    elapsed = _time.time() - t0

    if code != 0:
        _log(log_cb, f"[AVISO] npm install falhou com --prefer-offline. Tentando online...", "yellow")
        code, err = _stream_run(
            ["npm", "install", "--no-fund", "--no-audit"],
            str(root), log_cb, timeout=600
        )
        elapsed = _time.time() - t0
        if code != 0:
            _log(log_cb, f"[ERROR] npm install falhou (codigo {code}) apos {elapsed:.1f}s.", "red")
            return False, f"npm install falhou:\n{err}"

    try:
        nm_count = len(list(nm.iterdir())) if nm.is_dir() else 0
        _log(log_cb, f"[OK] npm install concluido em {elapsed:.1f}s - {nm_count} pacotes em node_modules/", "green")
    except Exception:
        _log(log_cb, f"[OK] npm install concluido em {elapsed:.1f}s", "green")

    # ── build ─────────────────────────────────────────────────────────────
    if not info["has_build"]:
        _log(log_cb, f"[AVISO] Nenhum script de build disponivel.", "yellow")
        for d in ["dist", "build", "out", "public"]:
            p = root / d
            if p.is_dir() and any(p.iterdir()):
                _log(log_cb, f"[OK] Pasta '{d}/' existente - usando como destino.", "green")
                return True, str(p)
        return True, str(root)

    _divider(log_cb)
    build_script = info["build_cmd"].replace("npm run ", "")
    _log(log_cb, f"[Build] Executando: $ npm run {build_script}", "cyan")
    t0 = _time.time()

    code, err = _stream_run(["npm", "run", build_script], str(root), log_cb, timeout=600)
    elapsed   = _time.time() - t0

    if code != 0:
        _log(log_cb, f"[ERROR] Build falhou apos {elapsed:.1f}s (codigo {code}).", "red")
        _log(log_cb, f"[ERROR] Verifique os erros acima.", "red")
        return False, f"Build falhou:\n{err}"

    _log(log_cb, f"[OK] Build concluido em {elapsed:.1f}s!", "green")

    # ── pasta de saida ────────────────────────────────────────────────────
    fw = info.get("framework", "") or ""

    if "next" in fw.lower():
        candidates = ["out", ".next/static", ".next", "dist"]
    elif "angular" in fw.lower():
        dist_path = root / "dist"
        candidates = []
        if dist_path.is_dir():
            subs = [d for d in dist_path.iterdir() if d.is_dir()]
            candidates = [str(s.relative_to(root)) for s in subs]
        candidates += ["dist"]
    elif "gatsby" in fw.lower():
        candidates = ["public", "dist"]
    elif "remix" in fw.lower():
        candidates = ["build/client", "build", "public"]
    else:
        candidates = ["dist", "build", "out", "public", ".next"]

    for out_dir in candidates:
        p = root / out_dir
        if p.is_dir():
            try:
                files   = [f for f in p.rglob("*") if f.is_file()]
                size_mb = sum(f.stat().st_size for f in files) / 1_048_576
                _log(log_cb, f"[Output] Pasta de saida: {out_dir}/ - {len(files)} arquivo(s), {size_mb:.1f} MB", "green")
            except Exception:
                _log(log_cb, f"[Output] Pasta de saida: {out_dir}/", "green")
            _divider(log_cb)
            return True, str(p)

    _log(log_cb, f"[AVISO] Pasta de saida nao detectada - servindo raiz.", "yellow")
    _divider(log_cb)
    return True, str(root)
