"""
NoxHost — Project Templates
Cria projetos novos a partir de templates pre-definidos.
Usa npx para scaffolding (React, Vue, Svelte) ou cria HTML puro manualmente.
"""
import logging
import shutil
from pathlib import Path
from typing import Callable, Optional, Tuple

logger = logging.getLogger("NoxHost.templates")

TEMPLATES_DIR = Path.home() / "NoxHost" / "projects"

AVAILABLE = [
    {
        "id": "react",
        "name": "React + Vite",
        "icon": "atom",
        "cmd": ["npx", "-y", "create-vite@latest", "{name}", "--template", "react"],
        "build_dir": "dist",
        "description": "React 18 com Vite (build rapido, HMR)",
    },
    {
        "id": "vue",
        "name": "Vue 3 + Vite",
        "icon": "component",
        "cmd": ["npx", "-y", "create-vite@latest", "{name}", "--template", "vue"],
        "build_dir": "dist",
        "description": "Vue 3 com Vite (Composition API)",
    },
    {
        "id": "svelte",
        "name": "Svelte + Vite",
        "icon": "flame",
        "cmd": ["npx", "-y", "create-vite@latest", "{name}", "--template", "svelte"],
        "build_dir": "dist",
        "description": "Svelte com Vite (compilador reativo)",
    },
    {
        "id": "vanilla",
        "name": "Vanilla (HTML/CSS/JS)",
        "icon": "file-code",
        "cmd": None,  # criado manualmente
        "build_dir": None,
        "description": "Site puro sem framework — apenas HTML, CSS e JS",
    },
    {
        "id": "tailwind",
        "name": "HTML + Tailwind CSS",
        "icon": "paintbrush",
        "cmd": None,  # criado manualmente com CDN
        "build_dir": None,
        "description": "HTML puro com Tailwind CSS via CDN",
    },
]

LogCb = Optional[Callable[[str, str], None]]


def _log(cb: LogCb, msg: str, color: str = "cyan"):
    if cb:
        cb(msg, color)
    logger.info(msg)


def get_templates() -> list:
    """Retorna lista de templates disponiveis."""
    return AVAILABLE


def create_project(template_id: str, project_name: str,
                   log_cb: LogCb = None) -> Tuple[bool, str]:
    """Cria um novo projeto a partir de um template."""
    TEMPLATES_DIR.mkdir(parents=True, exist_ok=True)

    tpl = next((t for t in AVAILABLE if t["id"] == template_id), None)
    if not tpl:
        return False, f"Template '{template_id}' nao encontrado."

    safe_name = "".join(c if c.isalnum() or c in "-_." else "-" for c in project_name)
    dest = TEMPLATES_DIR / safe_name

    if dest.exists():
        return False, f"Pasta '{safe_name}' ja existe em {TEMPLATES_DIR}"

    _log(log_cb, f"[Template] Criando projeto '{safe_name}' ({tpl['name']})...", "cyan")

    if tpl["cmd"] is None:
        # Templates manuais (HTML puro)
        return _create_manual(template_id, safe_name, dest, log_cb)

    # Templates via npx
    return _create_npx(tpl, safe_name, dest, log_cb)


def _create_npx(tpl: dict, name: str, dest: Path,
                log_cb: LogCb) -> Tuple[bool, str]:
    """Cria projeto via npx (React, Vue, Svelte, etc.)."""
    from network.utils import _stream_run

    cmd = [c.replace("{name}", name) for c in tpl["cmd"]]
    _log(log_cb, f"[Template] $ {' '.join(cmd)}", "text3")

    code, err = _stream_run(cmd, str(TEMPLATES_DIR), log_cb, timeout=300)

    if code != 0:
        _log(log_cb, f"[ERROR] Criacao do projeto falhou (codigo {code}).", "red")
        return False, f"Scaffold falhou:\n{err}"

    if not dest.is_dir():
        return False, f"Pasta de saida nao encontrada: {dest}"

    _log(log_cb, f"[OK] Projeto '{name}' criado com sucesso!", "green")
    _log(log_cb, f"[Template] Caminho: {dest}", "text3")

    return True, str(dest)


def _create_manual(template_id: str, name: str, dest: Path,
                   log_cb: LogCb) -> Tuple[bool, str]:
    """Cria projeto HTML puro manualmente."""
    dest.mkdir(parents=True, exist_ok=True)

    if template_id == "tailwind":
        _write_tailwind_template(dest, name)
    else:
        _write_vanilla_template(dest, name)

    _log(log_cb, f"[OK] Projeto '{name}' criado com sucesso!", "green")
    _log(log_cb, f"[Template] Caminho: {dest}", "text3")
    return True, str(dest)


def _write_vanilla_template(dest: Path, name: str):
    """Escreve template HTML puro."""
    (dest / "index.html").write_text(f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{name}</title>
  <link rel="stylesheet" href="style.css">
</head>
<body>
  <div class="container">
    <h1>{name}</h1>
    <p>Seu site esta no ar! Edite os arquivos para comecar.</p>
  </div>
  <script src="script.js"></script>
</body>
</html>
""", encoding="utf-8")

    (dest / "style.css").write_text("""* {
  box-sizing: border-box;
  margin: 0;
  padding: 0;
}

body {
  font-family: 'Segoe UI', system-ui, sans-serif;
  background: linear-gradient(135deg, #0f0f1a 0%, #1a1a2e 100%);
  color: #e2e8f0;
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
}

.container {
  text-align: center;
  padding: 3rem;
  background: rgba(255,255,255,0.05);
  border-radius: 24px;
  border: 1px solid rgba(255,255,255,0.1);
  backdrop-filter: blur(12px);
  max-width: 480px;
}

h1 {
  font-size: 2.4rem;
  font-weight: 700;
  background: linear-gradient(135deg, #a78bfa, #7c3aed);
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
  margin-bottom: 1rem;
}

p {
  color: #94a3b8;
  line-height: 1.6;
}
""", encoding="utf-8")

    (dest / "script.js").write_text("""// Seu JavaScript aqui
console.log('Site rodando!');
""", encoding="utf-8")


def _write_tailwind_template(dest: Path, name: str):
    """Escreve template HTML + Tailwind CDN."""
    (dest / "index.html").write_text(f"""<!DOCTYPE html>
<html lang="pt-BR" class="h-full">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{name}</title>
  <script src="https://cdn.tailwindcss.com"></script>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap" rel="stylesheet">
  <style>body {{ font-family: 'Inter', sans-serif; }}</style>
</head>
<body class="h-full bg-gradient-to-br from-slate-900 via-purple-900/20 to-slate-900 text-slate-100">
  <div class="min-h-full flex flex-col items-center justify-center p-8">
    <div class="text-center max-w-lg">
      <div class="w-20 h-20 rounded-2xl bg-purple-500/20 flex items-center justify-center mx-auto mb-8">
        <svg class="w-10 h-10 text-purple-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5 3v4M3 5h4M6 17v4m-2-2h4m5-16l2.286 6.857L21 12l-5.714 2.143L13 21l-2.286-6.857L5 12l5.714-2.143L13 3z"/>
        </svg>
      </div>
      <h1 class="text-4xl font-bold bg-gradient-to-r from-purple-400 to-pink-400 bg-clip-text text-transparent mb-4">{name}</h1>
      <p class="text-slate-400 text-lg leading-relaxed mb-8">Seu site com Tailwind CSS esta no ar! Comece a editar o <code class="text-purple-300 bg-purple-500/10 px-1.5 py-0.5 rounded">index.html</code></p>
      <div class="flex gap-3 justify-center">
        <a href="https://tailwindcss.com/docs" target="_blank" class="px-6 py-3 bg-purple-600 hover:bg-purple-700 rounded-xl font-medium transition-colors">Docs Tailwind</a>
        <a href="#" class="px-6 py-3 bg-white/5 hover:bg-white/10 border border-white/10 rounded-xl font-medium transition-colors">Saiba mais</a>
      </div>
    </div>
  </div>
</body>
</html>
""", encoding="utf-8")
