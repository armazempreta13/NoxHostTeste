import re
import time
import socket
import logging
import mimetypes
import threading
from pathlib import Path
from dataclasses import dataclass, field
from typing import List, Optional, Callable

logger = logging.getLogger("NoxHost.diagnostics")


@dataclass
class DiagnosticIssue:
    severity: str        # "error" | "warning" | "info"
    category: str        # "html" | "assets" | "network" | "ssl" | "config" | "performance"
    message: str
    file: Optional[str] = None
    suggestion: str = ""

    @property
    def icon(self) -> str:
        return {"error": "[X]", "warning": "[!]", "info": "[i]"}.get(self.severity, "[ ]")

    @property
    def color(self) -> str:
        return {"error": "red", "warning": "yellow", "info": "cyan"}.get(self.severity, "default")


class SiteDiagnostics:
    """Analisa uma pasta de site e reporta problemas encontrados."""

    def __init__(self, site_cfg: dict, log_cb: Optional[Callable] = None):
        self.cfg    = site_cfg
        self.log_cb = log_cb
        self.issues: List[DiagnosticIssue] = []

    def _log(self, msg: str, color: str = "cyan"):
        if self.log_cb:
            self.log_cb(msg, color)
        try:
            logger.info(msg)
        except Exception:
            pass  # Nunca trava se o terminal nao suportar o charset

    def run_all(self) -> List[DiagnosticIssue]:
        """Executa todos os checks e retorna lista de problemas."""
        self.issues.clear()
        root = Path(self.cfg.get("path", "."))

        self._log("-" * 52, "text3")
        self._log("[Diagnostico] Analisando site...", "cyan")

        self._check_index(root)
        self._check_html_references(root)
        self._check_favicon(root)
        self._check_large_files(root)
        self._check_unknown_mimes(root)

        if self.cfg.get("https"):
            self._check_mixed_content(root)
            self._check_ssl_expiry()

        self._check_port_access()

        # Resumo
        errors   = sum(1 for i in self.issues if i.severity == "error")
        warnings = sum(1 for i in self.issues if i.severity == "warning")

        if errors == 0 and warnings == 0:
            self._log("[OK] Nenhum problema encontrado!", "success")
        else:
            self._log(
                f"[Diagnostico] {errors} erro(s)  {warnings} aviso(s)",
                "red" if errors else "yellow"
            )

        for issue in self.issues:
            self._log(f"  {issue.icon} [{issue.category.upper()}] {issue.message}", issue.color)
            if issue.suggestion:
                self._log(f"     -> {issue.suggestion}", "text3")

        self._log("-" * 52, "text3")
        return self.issues

    # ── Checks ──────────────────────────────────────────────────────────────

    def _check_index(self, root: Path):
        if not (root / "index.html").exists():
            self.issues.append(DiagnosticIssue(
                severity="error",
                category="html",
                message=f"index.html nao encontrado em '{root.name}/'",
                file=str(root),
                suggestion="Crie um index.html ou aponte o site para a pasta dist/ do build."
            ))

    def _check_html_references(self, root: Path):
        """Varre .html procurando src/href que apontam para arquivos inexistentes."""
        for html_file in root.rglob("*.html"):
            try:
                content = html_file.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                continue

            refs = re.findall(
                r'(?:src|href)=["\'](?!https?://|//|data:|mailto:|#|javascript:)([^"\'>\s]+)["\']',
                content
            )
            for ref in refs:
                clean = ref.split("?")[0].split("#")[0]
                if not clean:
                    continue
                target = (root / clean.lstrip("/")).resolve() if clean.startswith("/") \
                    else (html_file.parent / clean).resolve()
                try:
                    target.relative_to(root.resolve())
                except ValueError:
                    continue
                if not target.exists():
                    self.issues.append(DiagnosticIssue(
                        severity="error",
                        category="assets",
                        message=f"Referencia quebrada: '{clean}' em {html_file.name}",
                        file=str(html_file),
                        suggestion=f"O arquivo '{clean}' nao existe na pasta do site."
                    ))

    def _check_favicon(self, root: Path):
        favicons = ["favicon.ico", "favicon.png", "favicon.svg"]
        if not any((root / f).exists() for f in favicons):
            self.issues.append(DiagnosticIssue(
                severity="info",
                category="html",
                message="Nenhum favicon encontrado (browsers geram 404 automaticamente)",
                suggestion="Adicione um favicon.ico na raiz do site."
            ))

    def _check_large_files(self, root: Path, threshold: int = 1_048_576):
        """Arquivos de texto > 1MB sem compressao."""
        text_exts = {".html", ".css", ".js", ".mjs", ".json", ".svg", ".xml", ".txt"}
        for f in root.rglob("*"):
            if not f.is_file() or f.suffix.lower() not in text_exts:
                continue
            try:
                size = f.stat().st_size
                if size > threshold:
                    self.issues.append(DiagnosticIssue(
                        severity="info",
                        category="performance",
                        message=f"{f.name} ({size/1_048_576:.1f} MB) — arquivo grande, gzip recomendado",
                        suggestion="Considere minificar ou pre-comprimir este arquivo."
                    ))
            except Exception:
                pass

    def _check_unknown_mimes(self, root: Path):
        """Extensoes sem MIME type reconhecido."""
        checked: set = set()
        for f in root.rglob("*"):
            if not f.is_file():
                continue
            ext = f.suffix.lower()
            if not ext or ext in checked:
                continue
            checked.add(ext)
            mime, _ = mimetypes.guess_type(str(f))
            if mime is None:
                self.issues.append(DiagnosticIssue(
                    severity="info",
                    category="config",
                    message=f"Extensao '{ext}' sem MIME type definido (octet-stream)",
                    suggestion=f"Adicione '{ext}' ao MIME_MAP em core/handler.py se necessario."
                ))

    def _check_mixed_content(self, root: Path):
        """Referencias HTTP em site HTTPS = mixed content."""
        for html_file in root.rglob("*.html"):
            try:
                content = html_file.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                continue
            matches = re.findall(r'(?:src|href)=["\']http://[^"\']+["\']', content)
            for m in matches:
                self.issues.append(DiagnosticIssue(
                    severity="error",
                    category="ssl",
                    message=f"Mixed content: referencia HTTP em site HTTPS — {m[:70]}",
                    file=str(html_file),
                    suggestion="Troque 'http://' por 'https://' ou use '//' (protocol-relative)."
                ))

    def _check_ssl_expiry(self):
        """Avisa se o certificado SSL expira em menos de 30 dias."""
        try:
            from network.ssl_tools import cert_days_left, CERT_DIR
            days = cert_days_left()
            if days != -1 and days < 30:
                self.issues.append(DiagnosticIssue(
                    severity="warning",
                    category="ssl",
                    message=f"Certificado SSL expira em {days} dia(s)!",
                    suggestion="Remova ~/.noxhost_certs/ e reinicie para regenerar."
                ))
        except Exception:
            pass

    def _check_port_access(self):
        """Verifica se a porta do servidor esta respondendo localmente."""
        port = int(self.cfg.get("port", 0))
        if not port:
            return
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.settimeout(3)
                s.connect(("127.0.0.1", port))
        except Exception:
            self.issues.append(DiagnosticIssue(
                severity="warning",
                category="network",
                message=f"Porta {port} nao respondeu ao teste de conexao local",
                suggestion="Verifique se o servidor iniciou corretamente ou ha firewall bloqueando."
            ))


def run_diagnostics_async(site_cfg: dict, log_cb: Optional[Callable], delay: float = 2.0):
    """Inicia o diagnostico em thread separada apos `delay` segundos."""
    def _worker():
        time.sleep(delay)
        diag = SiteDiagnostics(site_cfg, log_cb)
        diag.run_all()

    t = threading.Thread(target=_worker, daemon=True)
    t.start()
    return t
