"""
NoxHost — Auto-Update Checker
Verifica no GitHub Releases se ha versao nova disponivel.
Mostra changelog com detalhes do que mudou.
"""
import hashlib
import logging
import re
import threading
import time
from pathlib import Path
from typing import Optional, Callable

logger = logging.getLogger("NoxHost.updater")

# --- Import seguro da versao atual ---
try:
    from ui.theme import APP_VERSION
    CURRENT_VER: str = APP_VERSION
except ImportError:
    logger.warning("ui.theme nao encontrado, usando versao fallback 0.0.0")
    CURRENT_VER = "0.0.0"

GITHUB_REPO  = "armazempreta13/NoxHostTeste"
CHECK_URL    = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
RELEASES_URL = f"https://github.com/{GITHUB_REPO}/releases"

# Preferencia de asset: .exe tem prioridade sobre .zip
_ASSET_PRIORITY = (".exe", ".zip", ".tar.gz")

# Evento global para cancelar downloads em andamento
_cancel_event = threading.Event()


# ---------------------------------------------------------------------------
# Helpers internos
# ---------------------------------------------------------------------------

def _parse_semver(v: str) -> tuple:
    """Converte '4.1.0' em (4, 1, 0) para comparacao numerica."""
    v = v.lstrip("vV").strip()
    parts = re.split(r"[.\-]", v)
    try:
        return tuple(int(p) for p in parts[:3])
    except ValueError:
        logger.warning(f"Nao foi possivel parsear versao: '{v}', usando (0,0,0)")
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
    sections: dict[str, list[str]] = {
        "added":   [],
        "changed": [],
        "fixed":   [],
        "other":   [],
    }

    if not body:
        return sections

    section_map = {
        "novidades": "added",  "added": "added",      "novo": "added",
        "adicionado": "added", "features": "added",   "new": "added",
        "corrigido": "fixed",  "fixed": "fixed",      "bugs": "fixed",
        "bugfix": "fixed",     "fixes": "fixed",      "correcoes": "fixed",
        "mudancas": "changed", "changed": "changed",  "alterado": "changed",
        "alteracoes": "changed", "breaking": "changed",
        "melhorias": "changed", "improvements": "changed", "improved": "changed",
    }

    current_section = "other"

    for line in body.splitlines():
        line = line.strip()
        if not line:
            continue

        header_match = re.match(r'^#{1,3}\s+(.+)', line)
        if header_match:
            header = header_match.group(1).strip().lower()
            header = re.sub(r'[^\w\s]', '', header).strip()
            current_section = next(
                (sec for key, sec in section_map.items() if key in header),
                "other"
            )
            continue

        item_match = re.match(r'^[-*]\s+(.+)', line)
        if item_match:
            sections[current_section].append(item_match.group(1).strip())
        elif not line.startswith('#'):
            sections[current_section].append(line)

    return sections


def _pick_best_asset(assets: list[dict]) -> dict:
    """Escolhe o melhor asset de download com base em _ASSET_PRIORITY."""
    for ext in _ASSET_PRIORITY:
        for asset in assets:
            if asset.get("name", "").lower().endswith(ext):
                return asset
    # Fallback: retorna o primeiro asset disponivel
    return assets[0] if assets else {}


def _sha256_file(path: Path) -> str:
    """Calcula SHA-256 de um arquivo em disco."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _fetch_with_retry(url: str, max_retries: int = 3, **kwargs):
    """GET com retry exponencial em caso de timeout ou erro de rede."""
    import requests

    delay = 1.5
    last_exc = None
    for attempt in range(1, max_retries + 1):
        try:
            return requests.get(url, **kwargs)
        except (requests.Timeout, requests.ConnectionError) as e:
            last_exc = e
            if attempt < max_retries:
                logger.debug(f"Tentativa {attempt} falhou ({e}), aguardando {delay:.1f}s...")
                time.sleep(delay)
                delay *= 2
    raise last_exc


# ---------------------------------------------------------------------------
# API publica
# ---------------------------------------------------------------------------

def check_update(callback: Optional[Callable] = None) -> None:
    """Verifica se ha atualizacao disponivel (async, nao bloqueia a UI)."""

    def _run() -> None:
        try:
            import requests  # lazy import

            resp = _fetch_with_retry(
                CHECK_URL,
                max_retries=3,
                timeout=8,
                headers={
                    "Accept": "application/vnd.github.v3+json",
                    "User-Agent": f"NoxHost/{CURRENT_VER}",
                },
            )

            if resp.status_code != 200:
                logger.debug(f"GitHub API retornou {resp.status_code}")
                if callback:
                    callback({"available": False, "current": CURRENT_VER,
                              "error": f"HTTP {resp.status_code}"})
                return

            data = resp.json()
            latest_tag = data.get("tag_name", "")
            latest_ver = _parse_semver(latest_tag)
            current    = _parse_semver(CURRENT_VER)

            if latest_ver > current:
                body      = data.get("body") or ""
                changelog = _parse_changelog(body)        # usa body completo
                assets    = [
                    {
                        "name": a["name"],
                        "url":  a["browser_download_url"],
                        "size": a.get("size", 0),
                    }
                    for a in (data.get("assets") or [])
                ]

                best_asset   = _pick_best_asset(assets)
                download_url  = best_asset.get("url", "")
                download_size = best_asset.get("size", 0)

                info = {
                    "available":     True,
                    "current":       CURRENT_VER,
                    "latest":        latest_tag.lstrip("vV"),
                    "release_name":  data.get("name", latest_tag),
                    "url":           data.get("html_url", f"{RELEASES_URL}/latest"),
                    "download_url":  download_url,
                    "download_size": download_size,
                    "body_raw":      body,               # sem truncamento
                    "changelog":     changelog,
                    "published_at":  data.get("published_at", ""),
                    "assets":        assets,
                }
                logger.info(f"Atualizacao disponivel: {CURRENT_VER} -> {latest_tag}")
                if callback:
                    callback(info)
            else:
                logger.debug(f"NoxHost ja esta atualizado ({CURRENT_VER})")
                if callback:
                    callback({"available": False, "current": CURRENT_VER})

        except ImportError:
            logger.warning("Biblioteca 'requests' nao instalada; check de update ignorado.")
        except Exception as e:
            logger.debug(f"Falha no check de update: {e}")
            if callback:
                callback({"available": False, "current": CURRENT_VER, "error": str(e)})

    threading.Thread(target=_run, daemon=True, name="NoxUpdate").start()


def cancel_download() -> None:
    """Sinaliza para cancelar um download em andamento."""
    _cancel_event.set()


def download_update(
    url: str,
    callback: Optional[Callable] = None,
    expected_sha256: Optional[str] = None,
) -> None:
    """
    Baixa o arquivo de atualizacao em background.

    Args:
        url:             URL direta do asset.
        callback:        Chamado com dict de progresso/status.
        expected_sha256: Hash esperado do arquivo (verificacao de integridade).
                         Se None, a verificacao e ignorada.

    Eventos de callback:
        {"status": "downloading", "pct": int, "downloaded": int, "total": int}
        {"status": "done",  "path": str, "sha256": str, "ok": True}
        {"status": "error", "error": str, "ok": False}
        {"status": "cancelled", "ok": False}
    """
    _cancel_event.clear()

    def _run() -> None:
        dest: Optional[Path] = None
        try:
            import requests  # lazy import

            tmp_dir = Path.home() / "NoxHost" / "updates"
            tmp_dir.mkdir(parents=True, exist_ok=True)

            filename = url.split("/")[-1] or "update_download"
            dest = tmp_dir / filename

            logger.info(f"Iniciando download: {url} -> {dest}")

            resp = _fetch_with_retry(url, max_retries=2, stream=True, timeout=300)
            resp.raise_for_status()

            total      = int(resp.headers.get("content-length", 0))
            downloaded = 0

            with open(dest, "wb") as f:
                for chunk in resp.iter_content(chunk_size=65536):
                    if _cancel_event.is_set():
                        logger.info("Download cancelado pelo usuario.")
                        # Remove arquivo incompleto
                        try:
                            dest.unlink(missing_ok=True)
                        except Exception:
                            pass
                        if callback:
                            callback({"status": "cancelled", "ok": False})
                        return

                    f.write(chunk)
                    downloaded += len(chunk)

                    if callback and total:
                        callback({
                            "status":     "downloading",
                            "pct":        int(downloaded / total * 100),
                            "downloaded": downloaded,
                            "total":      total,
                        })

            # Verificacao de integridade
            sha256 = _sha256_file(dest)
            logger.info(f"Download concluido: {dest} (sha256={sha256})")

            if expected_sha256 and sha256 != expected_sha256.lower():
                dest.unlink(missing_ok=True)
                msg = f"Hash invalido: esperado {expected_sha256}, obtido {sha256}"
                logger.error(msg)
                if callback:
                    callback({"status": "error", "error": msg, "ok": False})
                return

            if callback:
                callback({"status": "done", "path": str(dest),
                          "sha256": sha256, "ok": True})

        except ImportError:
            logger.warning("Biblioteca 'requests' nao instalada; download ignorado.")
            if callback:
                callback({"status": "error",
                          "error": "'requests' nao disponivel", "ok": False})
        except Exception as e:
            logger.error(f"Falha no download: {e}")
            # Limpa arquivo corrompido se existir
            if dest and dest.exists():
                try:
                    dest.unlink(missing_ok=True)
                except Exception:
                    pass
            if callback:
                callback({"status": "error", "error": str(e), "ok": False})

    threading.Thread(target=_run, daemon=True, name="NoxDownload").start()