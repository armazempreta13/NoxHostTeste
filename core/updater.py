"""
NoxHost — Auto-Update Checker
Verifica no GitHub Releases se ha versao nova disponivel.
Mostra changelog com detalhes do que mudou.
"""
import logging
import re
import threading
from typing import Optional, Callable
from ui.theme import APP_VERSION

logger = logging.getLogger("NoxHost.updater")

GITHUB_REPO  = "armazempreta13/NoxHostTeste"
CHECK_URL    = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
RELEASES_URL = f"https://github.com/{GITHUB_REPO}/releases"
CURRENT_VER  = APP_VERSION


def _parse_semver(v: str) -> tuple:
    """Converte '4.1.0' em (4, 1, 0) para comparacao."""
    v = v.lstrip("vV").strip()
    parts = v.split(".")
    try:
        return tuple(int(p) for p in parts[:3])
    except ValueError:
        return (0, 0, 0)


def _parse_changelog(body: str) -> dict:
    """Extrai secoes do changelog do corpo da release.

    Espera formato como:
    ## Novidades
    - Feature X
    ## Corrigido
    - Bug Y
    ## Mudancas
    - Alteracao Z
    """
    sections = {
        "added": [],     # Novidades / Added / Novo
        "changed": [],   # Mudancas / Changed / Alterado
        "fixed": [],     # Corrigido / Fixed / Bugs
        "other": [],     # Tudo que nao se encaixa
    }

    if not body:
        return sections

    current_section = "other"
    section_map = {
        "novidades": "added", "added": "added", "novo": "added",
        "adicionado": "added", "features": "added", "new": "added",
        "corrigido": "fixed", "fixed": "fixed", "bugs": "fixed",
        "bugfix": "fixed", "fixes": "fixed", "correcoes": "fixed",
        "mudancas": "changed", "changed": "changed", "alterado": "changed",
        "alteracoes": "changed", "breaking": "changed", "melhorias": "changed",
        "improvements": "changed", "improved": "changed",
    }

    for line in body.splitlines():
        line = line.strip()
        if not line:
            continue

        # Detecta cabecalho de secao (## Novidades, ### Fixed, etc.)
        header_match = re.match(r'^#{1,3}\s+(.+)', line)
        if header_match:
            header = header_match.group(1).strip().lower()
            # Remove emojis e caracteres especiais
            header = re.sub(r'[^\w\s]', '', header).strip()
            for key, section in section_map.items():
                if key in header:
                    current_section = section
                    break
            else:
                current_section = "other"
            continue

        # Detecta item de lista (- item, * item)
        item_match = re.match(r'^[-*]\s+(.+)', line)
        if item_match:
            sections[current_section].append(item_match.group(1).strip())
        elif line and not line.startswith('#'):
            sections[current_section].append(line)

    return sections


def check_update(callback: Optional[Callable] = None):
    """Verifica se ha atualizacao disponivel (async, nao bloqueia)."""
    def _run():
        try:
            import requests
            resp = requests.get(CHECK_URL, timeout=8, headers={
                "Accept": "application/vnd.github.v3+json",
                "User-Agent": f"NoxHost/{CURRENT_VER}",
            })
            if resp.status_code != 200:
                logger.debug(f"GitHub API retornou {resp.status_code}")
                if callback:
                    callback({"available": False, "current": CURRENT_VER})
                return

            data = resp.json()
            latest_tag = data.get("tag_name", "")
            latest_ver = _parse_semver(latest_tag)
            current    = _parse_semver(CURRENT_VER)

            if latest_ver > current:
                body = data.get("body") or ""
                changelog = _parse_changelog(body)

                # Procura asset .exe para download direto
                download_url = ""
                download_size = 0
                for asset in (data.get("assets") or []):
                    name = asset.get("name", "").lower()
                    if name.endswith(".exe") or name.endswith(".zip"):
                        download_url = asset.get("browser_download_url", "")
                        download_size = asset.get("size", 0)
                        break

                info = {
                    "available":     True,
                    "current":       CURRENT_VER,
                    "latest":        latest_tag.lstrip("vV"),
                    "release_name":  data.get("name", latest_tag),
                    "url":           data.get("html_url", f"{RELEASES_URL}/latest"),
                    "download_url":  download_url,
                    "download_size": download_size,
                    "body_raw":      body[:2000],
                    "changelog":     changelog,
                    "published_at":  data.get("published_at", ""),
                    "assets":        [
                        {"name": a["name"], "url": a["browser_download_url"],
                         "size": a["size"]}
                        for a in (data.get("assets") or [])
                    ],
                }
                logger.info(f"Atualizacao disponivel: {CURRENT_VER} -> {latest_tag}")
                if callback:
                    callback(info)
            else:
                logger.debug(f"NoxHost atualizado ({CURRENT_VER})")
                if callback:
                    callback({"available": False, "current": CURRENT_VER})

        except ImportError:
            logger.debug("requests nao disponivel para check de update")
        except Exception as e:
            logger.debug(f"Falha no check de update: {e}")

    threading.Thread(target=_run, daemon=True, name="NoxUpdate").start()


def download_update(url: str, callback: Optional[Callable] = None):
    """Baixa o arquivo de atualizacao em background."""
    def _run():
        try:
            import requests
            from pathlib import Path

            tmp_dir = Path.home() / "NoxHost" / "updates"
            tmp_dir.mkdir(parents=True, exist_ok=True)

            filename = url.split("/")[-1]
            dest = tmp_dir / filename

            logger.info(f"Baixando atualizacao: {url}")
            resp = requests.get(url, stream=True, timeout=300)
            total = int(resp.headers.get("content-length", 0))
            downloaded = 0

            with open(dest, "wb") as f:
                for chunk in resp.iter_content(chunk_size=65536):
                    f.write(chunk)
                    downloaded += len(chunk)
                    if callback and total:
                        pct = int(downloaded / total * 100)
                        callback({"status": "downloading", "pct": pct,
                                  "downloaded": downloaded, "total": total})

            logger.info(f"Download concluido: {dest}")
            if callback:
                callback({"status": "done", "path": str(dest), "ok": True})

        except Exception as e:
            logger.error(f"Falha no download: {e}")
            if callback:
                callback({"status": "error", "error": str(e), "ok": False})

    threading.Thread(target=_run, daemon=True, name="NoxDownload").start()
