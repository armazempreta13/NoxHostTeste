#!/usr/bin/env python3
"""
NoxHost — Inicializador
Usa pywebview para criar janela nativa com UI em HTML/CSS/JS.
Suporta System Tray (minimizar para bandeja do sistema).
"""
import sys
import logging
import threading
import os
from pathlib import Path


def main():
    try:
        import webview
    except ImportError:
        print("pywebview nao encontrado. Instale com: pip install pywebview", file=sys.stderr)
        sys.exit(1)

    html_file = Path(__file__).parent / "ui" / "app.html"
    if not html_file.exists():
        print(f"UI nao encontrada: {html_file}", file=sys.stderr)
        sys.exit(1)

    # ── Logging ───────────────────────────────────────────────────────────────
    log_file = Path.home() / "NoxHost" / "noxhost.log"
    log_file.parent.mkdir(parents=True, exist_ok=True)

    stream_handler = logging.StreamHandler(sys.stdout)
    try:
        stream_handler.stream.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)-8s] %(name)s: %(message)s",
        handlers=[
            logging.FileHandler(str(log_file), encoding="utf-8"),
            stream_handler,
        ]
    )

    from ui.api import NoxHostAPI

    api = NoxHostAPI(None)

    # ── Icone ─────────────────────────────────────────────────────────────────
    icon_path = None
    for candidate in ["img/icon.ico", "img/logoapenasimagem.png", "img/logonoxhost.png"]:
        p = Path(__file__).parent / candidate
        if p.exists():
            icon_path = p
            break

    icon_str = str(icon_path) if icon_path else None

    window = webview.create_window(
        title            = "NoxHost",
        url              = html_file.as_uri(),
        js_api           = api,
        width            = 1200,
        height           = 760,
        min_size         = (960, 620),
        resizable        = True,
        frameless        = False,
        easy_drag        = False,
        text_select      = False,
        background_color = "#F3F3F3",
    )

    api._window = window

    # ── System Tray ───────────────────────────────────────────────────────────
    tray_icon = None
    _really_quit = False

    def _create_tray():
        nonlocal tray_icon
        try:
            import pystray
            from PIL import Image

            if icon_path and icon_path.exists():
                img = Image.open(str(icon_path))
                # Redimensiona para 64x64 se necessario
                img = img.resize((64, 64), Image.LANCZOS)
            else:
                # Cria icone simples se nao houver arquivo
                img = Image.new("RGBA", (64, 64), (139, 92, 246, 255))

            def on_show(icon, item):
                window.show()
                window.restore()

            def on_quit(icon, item):
                nonlocal _really_quit
                _really_quit = True
                icon.stop()
                _shutdown_and_exit()

            menu = pystray.Menu(
                pystray.MenuItem("Abrir NoxHost", on_show, default=True),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("Sair", on_quit),
            )

            tray_icon = pystray.Icon("NoxHost", img, "NoxHost", menu)
            tray_icon.run()
        except ImportError:
            logging.debug("pystray nao encontrado — sem system tray")
        except Exception as e:
            logging.warning(f"System tray falhou: {e}")

    # Inicia tray em thread separada
    tray_thread = threading.Thread(target=_create_tray, daemon=True, name="NoxTray")
    tray_thread.start()

    # ── Shutdown ──────────────────────────────────────────────────────────────
    def _shutdown_and_exit():
        try:
            api.stop_all()
        except Exception:
            pass
        os._exit(0)

    def on_closing():
        nonlocal _really_quit
        if _really_quit:
            # Saida real (pelo menu do tray)
            _shutdown_and_exit()
            return
        # Minimiza para o tray em vez de fechar
        if tray_icon and tray_icon.visible:
            window.hide()
            return False  # Impede o fechamento
        else:
            # Se nao tem tray, encerra de verdade
            _shutdown_and_exit()

    window.events.closing += on_closing

    # ── Inicia pywebview ──────────────────────────────────────────────────────
    try:
        webview.start(
            icon         = icon_str,
            debug        = "--debug" in sys.argv,
            private_mode = False,
        )
    except Exception as e:
        logging.warning(f"Falha ao iniciar com icone: {e}")
        try:
            webview.start(
                debug        = "--debug" in sys.argv,
                private_mode = False,
            )
        except Exception as e2:
            logging.error(f"Falha critica: {e2}")
            sys.exit(1)

    # Quando webview.start() retorna, limpa tudo
    if tray_icon:
        try:
            tray_icon.stop()
        except Exception:
            pass
    _shutdown_and_exit()


if __name__ == "__main__":
    main()
