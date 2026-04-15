import logging
import json
from pathlib import Path
from typing import List

logger = logging.getLogger("NoxHost.config")

CONFIG_FILE = Path.home() / ".noxhost_config.json"


def load_cfg() -> List[dict]:
    """Carrega a configuração de sites do arquivo JSON."""
    if CONFIG_FILE.exists():
        try:
            data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return data
        except Exception as e:
            logger.warning(f"Falha ao carregar config: {e}")
    return []


def save_cfg(sites: List[dict]):
    """Salva a configuração de sites no arquivo JSON."""
    try:
        CONFIG_FILE.write_text(
            json.dumps(sites, indent=2, ensure_ascii=False),
            encoding="utf-8"
        )
    except Exception as e:
        logger.error(f"Não foi possível salvar config: {e}")
