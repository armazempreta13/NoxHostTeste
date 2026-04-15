import gzip
import io
import base64
import hashlib
import email.utils
import urllib.parse
import mimetypes
import logging
from html import escape
from http.server import BaseHTTPRequestHandler
from datetime import datetime
from pathlib import Path
from collections import defaultdict, deque
from typing import Optional
import time

logger = logging.getLogger("NoxHost.handler")

try:
    from core.analytics import record as _record_analytics
except Exception:
    def _record_analytics(*a, **kw): pass

mimetypes.init()

MIME_MAP = {
    ".html":  "text/html; charset=utf-8",
    ".htm":   "text/html; charset=utf-8",
    ".css":   "text/css; charset=utf-8",
    ".js":    "application/javascript; charset=utf-8",
    ".mjs":   "application/javascript; charset=utf-8",
    ".jsx":   "application/javascript; charset=utf-8",
    ".ts":    "application/javascript; charset=utf-8",
    ".tsx":   "application/javascript; charset=utf-8",
    ".json":  "application/json; charset=utf-8",
    ".wasm":  "application/wasm",
    ".xml":   "application/xml",
    ".svg":   "image/svg+xml",
    ".png":   "image/png",
    ".jpg":   "image/jpeg",
    ".jpeg":  "image/jpeg",
    ".gif":   "image/gif",
    ".webp":  "image/webp",
    ".avif":  "image/avif",
    ".ico":   "image/x-icon",
    ".woff":  "font/woff",
    ".woff2": "font/woff2",
    ".ttf":   "font/ttf",
    ".otf":   "font/otf",
    ".mp4":   "video/mp4",
    ".webm":  "video/webm",
    ".ogv":   "video/ogg",
    ".mp3":   "audio/mpeg",
    ".ogg":   "audio/ogg",
    ".wav":   "audio/wav",
    ".flac":  "audio/flac",
    ".pdf":   "application/pdf",
    ".txt":   "text/plain; charset=utf-8",
    ".md":    "text/plain; charset=utf-8",
    ".zip":   "application/zip",
}

CHUNK_SIZE = 64 * 1024  # 64KB streaming

# ── Rate Limiter global ─────────────────────────────────────────────────────
#  _fail_tracker  = para auth brute-force
# _rate_tracker   = para requisicoes gerais (DDoS basico)
_fail_tracker: dict = defaultdict(list)
_rate_tracker: dict = defaultdict(deque)
_MAX_FAILS   = 10
_FAIL_WINDOW = 60   # segundos
_RATE_LIMIT  = 120  # max requisicoes por segundo por IP
_BLOCKED_IPS: set = set()  # IPs permanentemente bloqueados

# ── Gzip cache ───────────────────────────────────────────────────────────────
_gz_cache: dict = {}  # path_str -> (mtime, compressed_bytes)


def _fmt_size(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


def _get_gzipped(path: Path, data: bytes) -> bytes:
    key  = str(path)
    mtime = path.stat().st_mtime
    cached = _gz_cache.get(key)
    if cached and cached[0] == mtime:
        return cached[1]
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", compresslevel=6) as gz:
        gz.write(data)
    compressed = buf.getvalue()
    _gz_cache[key] = (mtime, compressed)
    return compressed


class SiteHandler(BaseHTTPRequestHandler):
    site_cfg: dict = {}
    _log_cb = None
    _webhook_cb = None

    # ── Logging + Analytics ─────────────────────────────────────────────

    def log_message(self, fmt, *args):
        code   = args[1] if len(args) > 1 else "---"
        req    = args[0] if args else fmt
        ts     = datetime.now().strftime("%H:%M:%S")
        client = self.client_address[0]
        line   = f"[{ts}]  {client:<16}  {str(code):<4}  {req}"
        color  = ("green"  if str(code).startswith("2") else
                  "yellow" if str(code).startswith("3") else "red")
        if self._log_cb:
            self._log_cb(line, color)

    def log_error(self, fmt, *args):
        pass  # Suprime erros de conexao quebrada

    # ── Metodos HTTP ────────────────────────────────────────────────

    def do_GET(self):
        if not self._check_global_rate(): return
        # Webhook do GitHub
        if self.path.rstrip('/') == '/noxhost-webhook':
            self._handle_webhook()
            return
        if not self._check_auth(): return
        self._req_start = time.time()
        self._serve_path()
        self._record_analytics(200)

    def do_POST(self):
        if not self._check_global_rate(): return
        if self.path.rstrip('/') == '/noxhost-webhook':
            self._handle_webhook()
            return
        self._send_error(405, "Metodo nao permitido.")

    def do_HEAD(self):
        if not self._check_global_rate(): return
        if not self._check_auth(): return
        self._req_start = time.time()
        self._serve_path(head_only=True)

    def do_OPTIONS(self):
        self.send_response(204)
        self._add_cors()
        self.end_headers()

    # ── Webhook do GitHub ────────────────────────────────────────────

    def _handle_webhook(self):
        """Recebe POST do GitHub webhook e dispara rebuild."""
        import json as _json
        import hmac
        import hashlib as _hashlib

        content_len = int(self.headers.get('Content-Length', 0))
        body = b''
        if content_len > 0:
            try:
                body = self.rfile.read(content_len)
            except Exception:
                pass

        # Verificação HMAC opcional (se webhook_secret configurado)
        secret = self.site_cfg.get('webhook_secret', '')
        if secret:
            sig_header = self.headers.get('X-Hub-Signature-256', '')
            expected = 'sha256=' + hmac.new(
                secret.encode(), body, _hashlib.sha256
            ).hexdigest()
            if not hmac.compare_digest(sig_header, expected):
                self._send_error(403, 'Assinatura webhook invalida.')
                return

        # Parse payload
        event = self.headers.get('X-GitHub-Event', 'ping')
        try:
            payload = _json.loads(body) if body else {}
        except Exception:
            payload = {}

        if event == 'ping':
            resp = b'{"ok":true,"msg":"pong"}'
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(resp)))
            self.end_headers()
            try:
                self.wfile.write(resp)
            except Exception:
                pass
            if self._log_cb:
                self._log_cb('[Webhook] Ping recebido do GitHub.', 'cyan')
            return

        if event == 'push':
            ref = payload.get('ref', '')
            pusher = payload.get('pusher', {}).get('name', 'unknown')
            if self._log_cb:
                self._log_cb(f'[Webhook] Push de {pusher} em {ref}', 'cyan')
            # Dispara callback de rebuild
            if self._webhook_cb:
                try:
                    self._webhook_cb()
                except Exception as e:
                    if self._log_cb:
                        self._log_cb(f'[Webhook] Erro no rebuild: {e}', 'red')

        resp = b'{"ok":true}'
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(resp)))
        self.end_headers()
        try:
            self.wfile.write(resp)
        except Exception:
            pass

    # ── Analytics recording ──────────────────────────────────────────

    def _record_analytics(self, status: int):
        """Registra a requisição no analytics SQLite."""
        try:
            ms = int((time.time() - getattr(self, '_req_start', time.time())) * 1000)
            port = self.server.server_address[1]
            _record_analytics(
                port=port,
                ip=self.client_address[0],
                method=getattr(self, 'command', 'GET'),
                path=self.path,
                status=status,
                bytes_sent=0,
                ms=ms,
            )
        except Exception:
            pass

    # ── Rate Limiting ────────────────────────────────────────────────

    def _check_global_rate(self) -> bool:
        """Bloqueia IPs que excedem _RATE_LIMIT req/s."""
        ip = self.client_address[0]
        if ip in _BLOCKED_IPS:
            self._send_error(429, "IP bloqueado temporariamente.")
            return False
        now = time.time()
        dq  = _rate_tracker[ip]
        dq.append(now)
        while dq and now - dq[0] > 1.0:
            dq.popleft()
        if len(dq) > _RATE_LIMIT:
            # Bloqueia por 60s
            _BLOCKED_IPS.add(ip)
            def _unblock():
                import time as _t; _t.sleep(60); _BLOCKED_IPS.discard(ip)
            import threading as _th
            _th.Thread(target=_unblock, daemon=True).start()
            if self._log_cb:
                self._log_cb(f"[Rate] IP {ip} bloqueado por excesso de requisicoes.", "red")
            self._send_error(429, "Muitas requisicoes. Tente novamente em 60s.")
            return False
        return True

    def _check_auth(self) -> bool:
        cfg = self.site_cfg
        if not cfg.get("auth_enabled"): return True
        user  = cfg.get("auth_user", "")
        phash = cfg.get("auth_pass_hash", "")
        if not user: return True

        ip  = self.client_address[0]
        now = time.time()
        _fail_tracker[ip] = [t for t in _fail_tracker[ip] if now - t < _FAIL_WINDOW]
        if len(_fail_tracker[ip]) >= _MAX_FAILS:
            self._send_error(429, "Muitas tentativas. Tente novamente em 60 segundos.")
            return False

        ah = self.headers.get("Authorization", "")
        if ah.startswith("Basic "):
            try:
                decoded = base64.b64decode(ah[6:]).decode("utf-8", errors="replace")
                u, _, p = decoded.partition(":")
                if u == user and hashlib.sha256(p.encode()).hexdigest() == phash:
                    return True
            except Exception:
                pass

        _fail_tracker[ip].append(time.time())
        realm = escape(cfg.get("name", "NoxHost"))
        self.send_response(401)
        self.send_header("WWW-Authenticate", f'Basic realm="{realm}"')
        self.send_header("Content-Type", "text/html; charset=utf-8")
        body = b"<h1>401 - Credenciais inv\xc3\xa1lidas.</h1>"
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body)
        except Exception:
            pass
        return False

    # ── Serve ────────────────────────────────────────────────────────────────

    def _serve_path(self, head_only: bool = False):
        raw_path = urllib.parse.unquote(self.path, encoding="utf-8", errors="replace")
        url_path = raw_path.split("?")[0].split("#")[0]

        root   = Path(self.site_cfg.get("path", ".")).resolve()
        rel    = url_path.lstrip("/") or ""
        target = (root / rel).resolve()

        # Path traversal protection
        try:
            target.relative_to(root)
        except ValueError:
            self._send_error(403, "Acesso negado.")
            return

        if target.is_dir():
            if not url_path.endswith("/"):
                self.send_response(301)
                self.send_header("Location", url_path + "/")
                self.end_headers()
                return
            idx = target / "index.html"
            if idx.exists():
                self._send_file(idx, head_only)
            else:
                self._send_listing(target, url_path, head_only)
            return

        if not target.exists():
            # SPA fallback para React/Vite com roteamento client-side
            spa_index = root / "index.html"
            if spa_index.exists() and url_path != "/index.html":
                self._send_file(spa_index, head_only)
                return
            self._send_error(404, f"Arquivo não encontrado: {escape(url_path)}")
            return

        self._send_file(target, head_only)

    def _send_file(self, path: Path, head_only: bool):
        try:
            stat = path.stat()
        except Exception as e:
            self._send_error(500, f"Erro ao acessar arquivo: {escape(str(e))}")
            return

        # ── ETag / 304 Not Modified ──────────────────────────────────────
        etag = f'"{hashlib.md5(f"{path}{stat.st_mtime}{stat.st_size}".encode()).hexdigest()}"'
        last_modified = email.utils.formatdate(stat.st_mtime, usegmt=True)

        if self.headers.get("If-None-Match") == etag:
            self.send_response(304)
            self.send_header("ETag", etag)
            self.end_headers()
            return

        # ── MIME ─────────────────────────────────────────────────────────
        ext  = path.suffix.lower()
        mime = MIME_MAP.get(ext)
        if not mime:
            mime, _ = mimetypes.guess_type(str(path))
        if not mime:
            mime = "application/octet-stream"

        text_type = mime.startswith(("text/", "application/javascript", "application/json"))

        # ── Streaming grande vs buffer ────────────────────────────────────
        # Arquivos > 10MB servidos por streaming para não estourar RAM
        STREAM_THRESHOLD = 10 * 1024 * 1024

        if stat.st_size > STREAM_THRESHOLD:
            self._send_file_streaming(path, head_only, mime, stat, etag, last_modified)
            return

        # ── Leitura em buffer (normal) ────────────────────────────────────
        try:
            data = path.read_bytes()
        except PermissionError:
            self._send_error(403, "Sem permissão para ler o arquivo.")
            return
        except Exception as e:
            self._send_error(500, f"Erro ao ler arquivo: {escape(str(e))}")
            return

        # ── Gzip (com cache) ──────────────────────────────────────────────
        use_gz = (
            self.site_cfg.get("gzip", True)
            and "gzip" in self.headers.get("Accept-Encoding", "")
            and text_type
            and len(data) > 512
        )
        if use_gz:
            data = _get_gzipped(path, data)

        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("ETag", etag)
        self.send_header("Last-Modified", last_modified)
        self.send_header("Cache-Control", "no-cache, must-revalidate")
        self.send_header("X-Content-Type-Options", "nosniff")
        if use_gz:
            self.send_header("Content-Encoding", "gzip")
        self._add_cors()
        self.end_headers()

        if not head_only:
            try:
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError):
                pass

        self._record_analytics(200)

    def _send_file_streaming(self, path: Path, head_only: bool,
                              mime: str, stat, etag: str, last_modified: str):
        """Streaming via chunks — para arquivos grandes (vídeos, etc.)."""
        file_size = stat.st_size

        # Range requests
        range_header = self.headers.get("Range", "")
        start, end = 0, file_size - 1
        status = 200

        if range_header.startswith("bytes="):
            try:
                parts = range_header[6:].split("-")
                start = int(parts[0]) if parts[0] else 0
                end   = int(parts[1]) if parts[1] else file_size - 1
                end   = min(end, file_size - 1)
                status = 206
            except Exception:
                start, end, status = 0, file_size - 1, 200

        length = end - start + 1

        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(length))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("ETag", etag)
        self.send_header("Last-Modified", last_modified)
        self.send_header("Cache-Control", "no-cache, must-revalidate")
        self.send_header("X-Content-Type-Options", "nosniff")
        if status == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{file_size}")
        self._add_cors()
        self.end_headers()

        if not head_only:
            try:
                with open(path, "rb") as f:
                    f.seek(start)
                    remaining = length
                    while remaining > 0:
                        chunk = f.read(min(CHUNK_SIZE, remaining))
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        remaining -= len(chunk)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def _send_listing(self, dir_path: Path, url_path: str, head_only: bool):
        try:
            entries = sorted(dir_path.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
        except PermissionError:
            self._send_error(403, "Sem permissão para listar este diretório.")
            return

        rows = ""
        if url_path not in ("/", ""):
            rows += '<tr><td class="ic">📁</td><td><a href="../">../</a></td><td>—</td><td>—</td></tr>\n'

        for e in entries:
            if e.name.startswith("."): continue
            icon  = "📁" if e.is_dir() else self._file_icon(e.suffix)
            link  = urllib.parse.quote(e.name) + ("/" if e.is_dir() else "")
            safe_name = escape(e.name)
            try:
                stat  = e.stat()
                size  = "—" if e.is_dir() else _fmt_size(stat.st_size)
                mtime = datetime.fromtimestamp(stat.st_mtime).strftime("%d/%m/%Y %H:%M")
            except Exception:
                size = mtime = "—"
            rows += (f'<tr><td class="ic">{icon}</td>'
                     f'<td><a href="{link}">{safe_name}{"/" if e.is_dir() else ""}</a></td>'
                     f'<td>{size}</td><td>{mtime}</td></tr>\n')

        site_name = escape(self.site_cfg.get("name", "Site"))
        html = f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(url_path)} — {site_name}</title>
<style>
  *{{box-sizing:border-box;margin:0;padding:0}}
  body{{font-family:'Segoe UI',sans-serif;background:#0f0f1a;color:#e2e8f0;padding:2rem 1.5rem;min-height:100vh}}
  h1{{color:#a78bfa;font-size:1.2rem;margin-bottom:1.5rem;border-bottom:1px solid #2a2a45;padding-bottom:.75rem}}
  table{{width:100%;border-collapse:collapse}}
  th{{text-align:left;color:#475569;font-size:.8rem;padding:.4rem .75rem;border-bottom:1px solid #2a2a45}}
  td{{padding:.45rem .75rem;border-bottom:1px solid #16162a;vertical-align:middle}}
  td.ic{{width:2rem;text-align:center}}
  a{{color:#a78bfa;text-decoration:none}}
  a:hover{{color:#7c3aed;text-decoration:underline}}
  tr:hover td{{background:#16162a}}
  .sz{{color:#475569;text-align:right;white-space:nowrap}}
  .dt{{color:#2a2a45;white-space:nowrap}}
  footer{{margin-top:2rem;color:#2a2a45;font-size:.75rem}}
</style>
</head>
<body>
<h1>📂 {escape(url_path)}</h1>
<table>
  <thead><tr><th></th><th>Nome</th><th class="sz">Tamanho</th><th class="dt">Modificado</th></tr></thead>
  <tbody>{rows}</tbody>
</table>
<footer>NoxHost — {site_name}</footer>
</body>
</html>"""
        data = html.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self._add_cors()
        self.end_headers()
        if not head_only:
            try:
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def _send_error(self, code: int, msg: str):
        html = (
            f'<!DOCTYPE html><html><head><meta charset="utf-8">'
            f'<title>{code}</title>'
            f'<style>body{{font-family:"Segoe UI",sans-serif;background:#0f0f1a;color:#e2e8f0;padding:3rem}}'
            f'h1{{color:#ef4444}}p{{color:#94a3b8;margin-top:.5rem}}</style></head>'
            f'<body><h1>{code}</h1><p>{msg}</p></body></html>'
        ).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(html)))
        self.end_headers()
        try:
            self.wfile.write(html)
        except Exception:
            pass
        self._record_analytics(code)

    def _add_cors(self):
        if self.site_cfg.get("cors", True):
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, HEAD, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "*")

    @staticmethod
    def _file_icon(ext: str) -> str:
        return {
            ".html": "🌐", ".htm": "🌐",
            ".css":  "🎨", ".js":  "⚙️", ".mjs": "⚙️",
            ".ts":   "📘", ".tsx": "⚛️", ".jsx": "⚛️",
            ".png":  "🖼️", ".jpg": "🖼️", ".jpeg": "🖼️",
            ".gif":  "🖼️", ".svg": "🖼️", ".webp": "🖼️",
            ".pdf":  "📄", ".txt": "📝", ".md":  "📝",
            ".mp4":  "🎬", ".mp3": "🎵", ".zip": "📦",
            ".json": "📋", ".xml": "📋", ".wasm": "🚀",
        }.get(ext.lower(), "📄")
