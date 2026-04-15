"""
NoxHost — Janela principal
Fluent Design System · Windows 11 · Light Mode
"""
import sys
import logging
import webbrowser
import threading
import tkinter as tk
from tkinter import ttk, messagebox
from typing import Dict, List, Optional
from pathlib import Path

from core.config import load_cfg, save_cfg
from core.server_instance import ServerInstance
from network.utils import get_local_ip, get_public_ip, get_all_ips
from ui.theme import C, F, APP_TITLE, APP_VERSION
from ui.components import (
    Btn, IconBtn, SideNavItem, Card, Badge, SiteCard,
    LogPanel, Separator, SectionLabel
)
from ui.dialogs import SiteDialog, GitHubDialog, QRWindow

logger = logging.getLogger("NoxHost.app")


class App(tk.Tk):
    """Janela principal do NoxHost — Fluent Design Windows 11."""

    def __init__(self):
        super().__init__()
        self.title(APP_TITLE)
        self.configure(bg=C["bg"])
        self.geometry("1160x720")
        self.minsize(900, 600)

        self.sites:    List[dict]                = load_cfg()
        self.servers:  Dict[int, ServerInstance] = {}
        self.selected: Optional[int]             = None
        self._current_page: str                  = "servers"

        self._setup_style()
        self._setup_logging()
        self._load_logo()
        self._build_ui()
        self._nav_to("servers")
        self._refresh_sites()
        self._tick_ip()
        self._bind_shortcuts()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    # ── Inicialização ────────────────────────────────────────────────────────

    def _setup_style(self):
        s = ttk.Style(self)
        try: s.theme_use("clam")
        except Exception: pass
        for orient in ("Vertical", "Horizontal"):
            s.configure(f"{orient}.TScrollbar",
                        background=C["surface_alt"], troughcolor=C["bg"],
                        arrowcolor=C["text3"], bordercolor=C["border"],
                        relief="flat", arrowsize=11)
        s.configure("TCombobox",
                    fieldbackground=C["input_bg"],
                    background=C["surface"],
                    foreground=C["text"],
                    arrowcolor=C["text2"])

    def _setup_logging(self):
        log_file = Path.home() / "NoxHost" / "noxhost.log"
        log_file.parent.mkdir(parents=True, exist_ok=True)
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s [%(levelname)-8s] %(name)s: %(message)s",
            handlers=[
                logging.FileHandler(str(log_file), encoding="utf-8"),
                logging.StreamHandler(sys.stdout),
            ]
        )

    def _load_logo(self):
        self._logo_img = None
        logo_path = Path(__file__).parent.parent / "img" / "logonoxhost.png"
        if logo_path.exists():
            try:
                img = tk.PhotoImage(file=str(logo_path))
                factor = max(1, img.width() // 28)
                self._logo_img = img.subsample(factor, factor)
                self.iconphoto(True, self._logo_img)
            except Exception:
                pass

    # ── Layout Principal ─────────────────────────────────────────────────────

    def _build_ui(self):
        # ── Barra de título / Faixa superior ─────────────────────────────
        title_bar = tk.Frame(self, bg=C["titlebar"], pady=0)
        title_bar.pack(fill="x")
        Separator(title_bar).pack(fill="x", side="bottom")

        inner_title = tk.Frame(title_bar, bg=C["titlebar"], padx=16, pady=10)
        inner_title.pack(fill="x")

        # Logo + título
        logo_row = tk.Frame(inner_title, bg=C["titlebar"])
        logo_row.pack(side="left")
        if self._logo_img:
            tk.Label(logo_row, image=self._logo_img,
                     bg=C["titlebar"]).pack(side="left", padx=(0, 8))
        tk.Label(logo_row, text=APP_TITLE,
                 bg=C["titlebar"], fg=C["text"], font=F["title"]).pack(side="left")
        tk.Label(logo_row, text=f" v{APP_VERSION}",
                 bg=C["titlebar"], fg=C["text3"], font=F["small"]).pack(side="left")

        # IPs à direita
        self.lbl_ip = tk.Label(inner_title, text="",
                                bg=C["titlebar"], fg=C["text2"], font=F["small"])
        self.lbl_ip.pack(side="right")

        # ── Corpo: Sidebar + Conteúdo ─────────────────────────────────────
        body = tk.Frame(self, bg=C["bg"])
        body.pack(fill="both", expand=True)

        # Sidebar esquerda
        self._sidebar = tk.Frame(body, bg=C["sidebar"], width=210)
        self._sidebar.pack(side="left", fill="y")
        self._sidebar.pack_propagate(False)
        tk.Frame(body, bg=C["border"], width=1).pack(side="left", fill="y")

        # Área de conteúdo
        self._content = tk.Frame(body, bg=C["bg"])
        self._content.pack(side="left", fill="both", expand=True)

        self._build_sidebar()
        self._build_page_servers()
        self._build_page_logs()
        self._build_page_settings()

        # ── Status bar ────────────────────────────────────────────────────
        sb = tk.Frame(self, bg=C["titlebar"], pady=4)
        sb.pack(fill="x", side="bottom")
        Separator(sb).pack(fill="x", side="top")
        self.lbl_status = tk.Label(sb, text="Pronto.",
                                    bg=C["titlebar"], fg=C["text2"], font=F["small"])
        self.lbl_status.pack(side="left", padx=14)
        self.lbl_run = tk.Label(sb, text="",
                                 bg=C["titlebar"], fg=C["green"], font=F["small"])
        self.lbl_run.pack(side="right", padx=14)

    # ── Sidebar ──────────────────────────────────────────────────────────────

    def _build_sidebar(self):
        s = self._sidebar

        # Padding superior
        tk.Frame(s, bg=C["sidebar"], height=8).pack(fill="x")

        self._nav_items: Dict[str, SideNavItem] = {}
        nav = [
            ("servers",  "🖥️",  "Servidores"),
            ("logs",     "📋",  "Logs"),
            ("settings", "⚙️",  "Ajustes"),
        ]
        for key, icon, label in nav:
            item = SideNavItem(
                s, icon=icon, label=label,
                active=(key == "servers"),
                cmd=lambda k=key: self._nav_to(k)
            )
            item.pack(fill="x", padx=6, pady=1)
            self._nav_items[key] = item

        # Separador + botão Adicionar Site
        tk.Frame(s, bg=C["sidebar"], height=8).pack()
        Separator(s).pack(fill="x", padx=10, pady=6)

        btn_frame = tk.Frame(s, bg=C["sidebar"], padx=10, pady=4)
        btn_frame.pack(fill="x")
        Btn(btn_frame, "+ Novo Site (Pasta)",
            cmd=self._add_site, style="accent").pack(fill="x", pady=2)
        Btn(btn_frame, "📦 Clonar do GitHub",
            cmd=self._add_site_github, style="default").pack(fill="x", pady=2)

    def _nav_to(self, key: str):
        self._current_page = key
        for k, item in self._nav_items.items():
            item.set_active(k == key)
        self._page_servers.pack_forget()
        self._page_logs.pack_forget()
        self._page_settings.pack_forget()
        {
            "servers":  self._page_servers,
            "logs":     self._page_logs,
            "settings": self._page_settings,
        }[key].pack(fill="both", expand=True)

    # ══════════════════════════════════════════════════════════════════════════
    #  Página: Servidores
    # ══════════════════════════════════════════════════════════════════════════

    def _build_page_servers(self):
        p = tk.Frame(self._content, bg=C["bg"])
        self._page_servers = p

        # ── Cabeçalho da página ───────────────────────────────────────────
        hdr = tk.Frame(p, bg=C["bg"], padx=20, pady=14)
        hdr.pack(fill="x")

        tk.Label(hdr, text="Servidores", bg=C["bg"],
                 fg=C["text"], font=F["display"]).pack(side="left", anchor="s")

        # Barra de ações (fica à direita, visível ao selecionar um site)
        self._action_bar = tk.Frame(hdr, bg=C["bg"])
        self._action_bar.pack(side="right", anchor="s")
        self._build_action_bar()

        Separator(p).pack(fill="x")

        # ── Corpo: lista (esq) + detalhes (dir) ───────────────────────────
        body = tk.Frame(p, bg=C["bg"])
        body.pack(fill="both", expand=True)

        # Painel esquerdo — lista de sites
        left = tk.Frame(body, bg=C["bg"], width=310)
        left.pack(side="left", fill="y")
        left.pack_propagate(False)
        tk.Frame(body, bg=C["border"], width=1).pack(side="left", fill="y")

        # Cabeçalho da lista
        list_hdr = tk.Frame(left, bg=C["bg"], padx=14, pady=10)
        list_hdr.pack(fill="x")
        tk.Label(list_hdr, text="Sites configurados", bg=C["bg"],
                 fg=C["text2"], font=F["small"]).pack(side="left")

        # Canvas scroll para a lista
        cnv = tk.Canvas(left, bg=C["bg"], highlightthickness=0)
        scr = ttk.Scrollbar(left, orient="vertical", command=cnv.yview)
        cnv.configure(yscrollcommand=scr.set)
        cnv.pack(side="left", fill="both", expand=True)
        scr.pack(side="right", fill="y")

        self._list_f = tk.Frame(cnv, bg=C["bg"])
        self._cnv_win = cnv.create_window((0, 0), window=self._list_f, anchor="nw")
        self._list_f.bind("<Configure>", lambda e: cnv.configure(scrollregion=cnv.bbox("all")))
        cnv.bind("<Configure>",  lambda e: cnv.itemconfig(self._cnv_win, width=e.width))
        cnv.bind("<MouseWheel>", lambda e: cnv.yview_scroll(int(-1*(e.delta/120)), "units"))

        # Painel direito — detalhes
        self._detail_pane = tk.Frame(body, bg=C["bg"])
        self._detail_pane.pack(side="left", fill="both", expand=True, padx=0, pady=0)
        self._show_empty_detail()

    def _build_action_bar(self):
        for w in self._action_bar.winfo_children():
            w.destroy()
        # Sempre visíveis (mas só fazem algo se hover selecionado)
        self.btn_add_inline = Btn(self._action_bar, "+ Novo Site", cmd=self._add_site, style="accent")
        self.btn_add_inline.pack(side="left", padx=(0, 4))

    def _build_site_action_bar(self, site: dict, running: bool):
        """Recria a barra de ações quando um site está selecionado."""
        for w in self._action_bar.winfo_children():
            w.destroy()

        if running:
            Btn(self._action_bar, "⏹  Parar",
                cmd=self._toggle_srv, style="danger").pack(side="left", padx=(0, 4))
        else:
            Btn(self._action_bar, "▶  Iniciar",
                cmd=self._toggle_srv, style="accent").pack(side="left", padx=(0, 4))

        Btn(self._action_bar, "🌐  Abrir",      cmd=self._open_url,   style="default").pack(side="left", padx=(0, 4))
        Btn(self._action_bar, "📱  QR Code",    cmd=self._show_qr,    style="default").pack(side="left", padx=(0, 4))
        Btn(self._action_bar, "🩺  Diagnóstico",cmd=self._run_diag,   style="default").pack(side="left", padx=(0, 4))
        Btn(self._action_bar, "✎  Editar",      cmd=self._edit_site,  style="default").pack(side="left", padx=(0, 4))
        Btn(self._action_bar, "🗑  Remover",     cmd=self._del_site,   style="danger").pack(side="left", padx=(0, 0))

    # ── Painel de detalhes do site ────────────────────────────────────────────

    def _show_empty_detail(self):
        for w in self._detail_pane.winfo_children():
            w.destroy()
        empty = tk.Frame(self._detail_pane, bg=C["bg"])
        empty.pack(expand=True)
        tk.Label(empty, text="🖥️", bg=C["bg"],
                 font=(F["display"][0], 48)).pack(pady=(0, 12))
        tk.Label(empty, text="Nenhum servidor selecionado",
                 bg=C["bg"], fg=C["text"], font=F["title"]).pack()
        tk.Label(empty,
                 text="Selecione um site na lista à esquerda\nou clique em \"+ Novo Site\" para começar.",
                 bg=C["bg"], fg=C["text2"], font=F["body"], justify="center").pack(pady=6)
        Btn(empty, "+ Novo Site", cmd=self._add_site, style="accent").pack(pady=14)

    def _show_site_detail(self, site: dict, running: bool):
        for w in self._detail_pane.winfo_children():
            w.destroy()

        port  = site.get("port", 0)
        proto = "https" if site.get("https") else "http"
        ip    = get_public_ip()
        url   = f"{proto}://{ip}:{port}"

        scroll_cnv = tk.Canvas(self._detail_pane, bg=C["bg"], highlightthickness=0)
        scrollbar  = ttk.Scrollbar(self._detail_pane, orient="vertical", command=scroll_cnv.yview)
        scroll_cnv.configure(yscrollcommand=scrollbar.set)
        scroll_cnv.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        inner = tk.Frame(scroll_cnv, bg=C["bg"])
        scroll_cnv.create_window((0, 0), window=inner, anchor="nw")
        inner.bind("<Configure>", lambda e: scroll_cnv.configure(scrollregion=scroll_cnv.bbox("all")))
        scroll_cnv.bind("<Configure>", lambda e: scroll_cnv.itemconfig(
            scroll_cnv.find_withtag("all")[0] if scroll_cnv.find_withtag("all") else None,
            width=e.width
        ))

        pad = {"padx": 24, "pady": 4}

        # ── Bloco de cabeçalho do site ────────────────────────────────────
        hdr_card = Card(inner, padx=20, pady=16)
        hdr_card.pack(fill="x", padx=20, pady=(20, 6))

        r1 = tk.Frame(hdr_card, bg=C["card"])
        r1.pack(fill="x")
        dot = C["green"] if running else C["text3"]
        tk.Label(r1, text="●", bg=C["card"], fg=dot,
                 font=(F["small"][0], 10)).pack(side="left")
        tk.Label(r1, text=f"  {site.get('name', '—')}",
                 bg=C["card"], fg=C["text"], font=F["title"]).pack(side="left")

        # URL clicável
        url_lbl = tk.Label(hdr_card, text=url, bg=C["card"],
                           fg=C["accent"] if running else C["text3"],
                           font=F["body"], cursor="hand2")
        url_lbl.pack(anchor="w", pady=(6, 2))
        url_lbl.bind("<Button-1>", lambda e: webbrowser.open(url) if running else None)

        # Path
        path_str = site.get("path", "")
        if path_str:
            path_lbl = tk.Label(hdr_card, text=f"📁  {path_str}",
                                bg=C["card"], fg=C["text2"], font=F["small"],
                                cursor="hand2")
            path_lbl.pack(anchor="w")
            path_lbl.bind("<Button-1>", lambda e: self._open_explorer(path_str))

        # Badges
        b_row = tk.Frame(hdr_card, bg=C["card"])
        b_row.pack(anchor="w", pady=(8, 0))
        if running:          Badge(b_row, "Online",   "online").pack(side="left", padx=(0,4))
        else:                Badge(b_row, "Offline",  "offline").pack(side="left", padx=(0,4))
        if site.get("https"): Badge(b_row, "HTTPS",   "https").pack(side="left", padx=(0,4))
        if site.get("auth_enabled"): Badge(b_row, "Auth", "auth").pack(side="left", padx=(0,4))
        if site.get("cors"): Badge(b_row, "CORS",     "cors").pack(side="left", padx=(0,4))
        if site.get("gzip"): Badge(b_row, "Gzip",     "cors").pack(side="left", padx=(0,4))

        # ── Tabela de informações ─────────────────────────────────────────
        info_card = Card(inner, padx=0, pady=0)
        info_card.pack(fill="x", padx=20, pady=6)

        info_title = tk.Frame(info_card, bg=C["card"], padx=16, pady=10)
        info_title.pack(fill="x")
        tk.Label(info_title, text="Configuração", bg=C["card"],
                 fg=C["text"], font=F["head"]).pack(side="left")
        tk.Button(info_title, text="✎ Editar", command=self._edit_site,
                  bg=C["card"], fg=C["accent_text"], relief="flat", bd=0,
                  font=F["small"], cursor="hand2").pack(side="right")
        Separator(info_card).pack(fill="x")

        rows = [
            ("Porta",      str(port)),
            ("Protocolo",  proto.upper()),
            ("Pasta",      path_str or "—"),
            ("CORS",       "Habilitado" if site.get("cors") else "Desabilitado"),
            ("Gzip",       "Habilitado" if site.get("gzip") else "Desabilitado"),
            ("Autenticação","Habilitada" if site.get("auth_enabled") else "Desabilitada"),
            ("UPnP",       "Habilitado" if site.get("upnp") else "Desabilitado"),
        ]
        if site.get("github_url"):
            rows.insert(0, ("Origem", site["github_url"]))

        for i, (label, value) in enumerate(rows):
            row_bg = C["surface_alt"] if i % 2 == 0 else C["card"]
            row = tk.Frame(info_card, bg=row_bg, padx=16, pady=7)
            row.pack(fill="x")
            tk.Label(row, text=label, bg=row_bg, fg=C["text2"],
                     font=F["small"], width=14, anchor="w").pack(side="left")
            tk.Label(row, text=value, bg=row_bg, fg=C["text"],
                     font=F["small"], anchor="w").pack(side="left")

        # ── Ações rápidas ─────────────────────────────────────────────────
        act_card = Card(inner, padx=16, pady=14)
        act_card.pack(fill="x", padx=20, pady=6)
        tk.Label(act_card, text="Ações", bg=C["card"],
                 fg=C["text"], font=F["head"]).pack(anchor="w", pady=(0, 10))
        btns = tk.Frame(act_card, bg=C["card"])
        btns.pack(anchor="w")

        if running:
            Btn(btns, "⏹  Parar servidor", cmd=self._toggle_srv, style="danger").pack(side="left", padx=(0,6))
        else:
            Btn(btns, "▶  Iniciar servidor", cmd=self._toggle_srv, style="accent").pack(side="left", padx=(0,6))

        Btn(btns, "🩺  Diagnóstico", cmd=self._run_diag, style="default").pack(side="left", padx=(0,6))
        if running:
            Btn(btns, "🌐  Abrir no browser", cmd=self._open_url, style="default").pack(side="left", padx=(0,6))
            Btn(btns, "📱  QR Code",           cmd=self._show_qr,  style="default").pack(side="left")

        # Se clonou do GitHub, mostrar botão Pull & Rebuild
        if site.get("github_url"):
            tk.Frame(act_card, bg=C["card"], height=8).pack()
            Btn(act_card, "🔄  Pull & Rebuild do GitHub",
                cmd=lambda: self._pull_and_rebuild(site), style="default").pack(anchor="w")

    @staticmethod
    def _open_explorer(path: str):
        import subprocess, platform
        try:
            if platform.system() == "Windows":
                subprocess.run(["explorer", Path(path).resolve()], check=False)
        except Exception:
            pass

    # ── Lista de sites ────────────────────────────────────────────────────────

    def _refresh_sites(self):
        for w in self._list_f.winfo_children():
            w.destroy()

        if not self.sites:
            tk.Label(self._list_f,
                     text="Nenhum site configurado.\nUse os botões\nna barra lateral.",
                     bg=C["bg"], fg=C["text3"],
                     font=F["small"], justify="center").pack(pady=40, padx=10)
            return

        for i, site in enumerate(self.sites):
            port    = site.get("port", 0)
            running = port in self.servers and self.servers[port].running
            sel     = i == self.selected

            card = SiteCard(
                self._list_f, site, running, sel,
                on_click=lambda i=i: self._select(i),
                on_double_click=lambda i=i: (self._select(i), self._toggle_srv())
            )
            card.pack(fill="x", padx=10, pady=3)

    def _select(self, idx: int):
        self.selected = idx
        self._refresh_sites()
        site    = self.sites[idx]
        port    = site.get("port", 0)
        running = port in self.servers and self.servers[port].running
        self._show_site_detail(site, running)
        self._build_site_action_bar(site, running)

    def _refresh_detail(self):
        if self.selected is not None and self.selected < len(self.sites):
            site    = self.sites[self.selected]
            port    = site.get("port", 0)
            running = port in self.servers and self.servers[port].running
            self._show_site_detail(site, running)
            self._build_site_action_bar(site, running)

    # ══════════════════════════════════════════════════════════════════════════
    #  Página: Logs
    # ══════════════════════════════════════════════════════════════════════════

    def _build_page_logs(self):
        p = tk.Frame(self._content, bg=C["bg"])
        self._page_logs = p

        hdr = tk.Frame(p, bg=C["bg"], padx=20, pady=14)
        hdr.pack(fill="x")
        tk.Label(hdr, text="Logs", bg=C["bg"],
                 fg=C["text"], font=F["display"]).pack(side="left", anchor="s")

        # Toolbar direita
        tb = tk.Frame(hdr, bg=C["bg"])
        tb.pack(side="right", anchor="s")
        Btn(tb, "🧹 Limpar", cmd=lambda: self.log_panel.clear(),
            style="ghost").pack(side="left", padx=(0, 4))

        Separator(p).pack(fill="x")

        # Log panel
        self.log_panel = LogPanel(p)
        self.log_panel.pack(fill="both", expand=True, padx=20, pady=16)

    # ══════════════════════════════════════════════════════════════════════════
    #  Página: Ajustes
    # ══════════════════════════════════════════════════════════════════════════

    def _build_page_settings(self):
        p = tk.Frame(self._content, bg=C["bg"])
        self._page_settings = p

        hdr = tk.Frame(p, bg=C["bg"], padx=20, pady=14)
        hdr.pack(fill="x")
        tk.Label(hdr, text="Ajustes", bg=C["bg"],
                 fg=C["text"], font=F["display"]).pack(side="left", anchor="s")
        Separator(p).pack(fill="x")

        body_f = tk.Frame(p, bg=C["bg"])
        body_f.pack(fill="both", expand=True, padx=20, pady=16)

        # Seção: Sobre
        sobre = Card(body_f, padx=0, pady=0)
        sobre.pack(fill="x", pady=(0, 12))
        hdr_s = tk.Frame(sobre, bg=C["card"], padx=16, pady=12)
        hdr_s.pack(fill="x")
        tk.Label(hdr_s, text="Sobre o NoxHost", bg=C["card"],
                 fg=C["text"], font=F["head"]).pack(side="left")
        Separator(sobre).pack(fill="x")

        from ui.theme import APP_VERSION
        from network.utils import REPOS_DIR
        from core.config import CONFIG_FILE

        infos = [
            ("Versão",          f"NoxHost v{APP_VERSION}"),
            ("Python",          sys.version.split()[0]),
            ("IP Local",        get_local_ip()),
            ("IP Público",      get_public_ip()),
            ("Config em",       str(CONFIG_FILE)),
            ("Repositórios em", str(REPOS_DIR)),
            ("Logs em",         str(Path.home() / "NoxHost" / "noxhost.log")),
        ]
        for i, (label, val) in enumerate(infos):
            row_bg = C["surface_alt"] if i % 2 == 0 else C["card"]
            row = tk.Frame(sobre, bg=row_bg, padx=16, pady=7)
            row.pack(fill="x")
            tk.Label(row, text=label, fg=C["text2"], bg=row_bg,
                     font=F["small"], width=18, anchor="w").pack(side="left")
            tk.Label(row, text=val,   fg=C["text"], bg=row_bg,
                     font=F["small"], anchor="w").pack(side="left")

        # Seção: Ações
        acao = Card(body_f, padx=16, pady=14)
        acao.pack(fill="x", pady=(0, 12))
        tk.Label(acao, text="Pastas e arquivos", bg=C["card"],
                 fg=C["text"], font=F["head"]).pack(anchor="w", pady=(0, 10))

        btn_row = tk.Frame(acao, bg=C["card"])
        btn_row.pack(anchor="w")
        Btn(btn_row, "📂  Pasta de configurações",
            cmd=lambda: self._open_explorer(str(CONFIG_FILE.parent)),
            style="default").pack(side="left", padx=(0, 6))
        Btn(btn_row, "📂  Repositórios clonados",
            cmd=lambda: self._open_explorer(str(REPOS_DIR)),
            style="default").pack(side="left", padx=(0, 6))
        Btn(btn_row, "📂  Logs",
            cmd=lambda: self._open_explorer(str(Path.home() / "NoxHost")),
            style="default").pack(side="left")

        # Seção: Atalhos
        atalhos = Card(body_f, padx=0, pady=0)
        atalhos.pack(fill="x")
        hdr_at = tk.Frame(atalhos, bg=C["card"], padx=16, pady=12)
        hdr_at.pack(fill="x")
        tk.Label(hdr_at, text="Atalhos de teclado", bg=C["card"],
                 fg=C["text"], font=F["head"]).pack(side="left")
        Separator(atalhos).pack(fill="x")

        shortcuts = [
            ("Ctrl + N",  "Adicionar novo site"),
            ("F5",        "Iniciar / Parar servidor selecionado"),
            ("F12",       "Executar diagnóstico"),
            ("Delete",    "Remover site selecionado"),
            ("Ctrl + L",  "Ir para Logs"),
            ("Ctrl + Q",  "Sair do NoxHost"),
        ]
        for i, (key, desc) in enumerate(shortcuts):
            row_bg = C["surface_alt"] if i % 2 == 0 else C["card"]
            row = tk.Frame(atalhos, bg=row_bg, padx=16, pady=7)
            row.pack(fill="x")
            tk.Label(row, text=key, fg=C["accent_text"], bg=row_bg,
                     font=F["body_b"], width=14, anchor="w").pack(side="left")
            tk.Label(row, text=desc, fg=C["text"], bg=row_bg,
                     font=F["small"]).pack(side="left")

    # ── Ações de Site ─────────────────────────────────────────────────────────

    def _add_site(self):
        dlg = SiteDialog(self)
        if dlg.result:
            self.sites.append(dlg.result)
            save_cfg(self.sites)
            self._select(len(self.sites) - 1)
            self._refresh_sites()
            self.log_panel.append(f"[+] '{dlg.result['name']}' adicionado.", "cyan")
            self._set_status(f"'{dlg.result['name']}' adicionado.")

    def _add_site_github(self):
        dlg = GitHubDialog(self, log_cb=self.log_panel.append)
        if dlg.result:
            self.sites.append(dlg.result)
            save_cfg(self.sites)
            self._select(len(self.sites) - 1)
            self._refresh_sites()
            self.log_panel.append(f"[Git] '{dlg.result['name']}' clonado.", "green")
            self._set_status(f"'{dlg.result['name']}' adicionado via GitHub.")
            self._nav_to("logs")

    def _edit_site(self):
        if self.selected is None: return
        site = self.sites[self.selected]
        dlg  = SiteDialog(self, site=dict(site))
        if dlg.result:
            port = site.get("port")
            if port in self.servers:
                self._stop_server(port)
            self.sites[self.selected] = dlg.result
            save_cfg(self.sites)
            self._refresh_sites()
            self._refresh_detail()
            self.log_panel.append(f"[✎] '{dlg.result['name']}' atualizado.", "cyan")

    def _del_site(self):
        if self.selected is None: return
        site = self.sites[self.selected]
        if not messagebox.askyesno(
            "Remover site",
            f"Remover '{site['name']}' da lista?\n(Os arquivos não serão apagados.)",
            parent=self
        ): return
        port = site.get("port")
        if port in self.servers:
            self._stop_server(port)
        self.sites.pop(self.selected)
        self.selected = None
        save_cfg(self.sites)
        self._refresh_sites()
        self._show_empty_detail()
        self._build_action_bar()
        self.log_panel.append("[🗑] Site removido.", "yellow")

    def _toggle_srv(self):
        if self.selected is None: return
        site = self.sites[self.selected]
        port = site.get("port")
        if port in self.servers and self.servers[port].running:
            self._stop_server(port)
        else:
            self._start_server(site)

    def _start_server(self, site: dict):
        name = site.get("name", "?")
        path = site.get("path", "")
        if not path or not Path(path).is_dir():
            messagebox.showerror(
                "Pasta inválida",
                f"A pasta do site '{name}' não existe:\n{path}\n\nEdite o site.",
                parent=self
            )
            return

        self._set_status(f"Iniciando '{name}'...", "text2")
        self.update()

        def log_cb(msg, color=None):
            self.after(0, lambda: self.log_panel.append(msg, color))

        inst = ServerInstance(site, log_cb)
        ok, result = inst.start()

        if ok:
            self.servers[site["port"]] = inst
            self.log_panel.append(f"[▶] '{name}' iniciado — {result}", "green")
            self._set_status(f"'{name}' online → {result}", "green")
        else:
            self.log_panel.append(f"[✖] Falha: {result}", "red")
            messagebox.showerror("Erro ao iniciar", result, parent=self)

        self._refresh_sites()
        self._refresh_detail()
        self._upd_run_count()

    def _stop_server(self, port: int):
        inst = self.servers.pop(port, None)
        if inst:
            name = inst.cfg.get("name", str(port))
            inst.stop()
            self.log_panel.append(f"[⏹] '{name}' parado.", "yellow")
            self._set_status(f"'{name}' parado.", "text2")
        self._refresh_sites()
        self._refresh_detail()
        self._upd_run_count()

    def _open_url(self):
        if self.selected is None: return
        site  = self.sites[self.selected]
        proto = "https" if site.get("https") else "http"
        webbrowser.open(f"{proto}://{get_public_ip()}:{site['port']}")

    def _show_qr(self):
        if self.selected is None: return
        site  = self.sites[self.selected]
        proto = "https" if site.get("https") else "http"
        url   = f"{proto}://{get_public_ip()}:{site['port']}"
        QRWindow(self, url, site.get("name", "Site"))

    def _run_diag(self):
        if self.selected is None: return
        site = self.sites[self.selected]
        self._nav_to("logs")
        self.log_panel.append("[🩺] Executando diagnóstico...", "cyan")

        def log_cb(msg, color=None):
            self.after(0, lambda: self.log_panel.append(msg, color))

        from core.diagnostics import SiteDiagnostics
        def _run():
            SiteDiagnostics(site, log_cb).run_all()
        threading.Thread(target=_run, daemon=True).start()

    def _pull_and_rebuild(self, site: dict):
        self._nav_to("logs")
        github_url  = site.get("github_url", "")
        repo_dir    = site.get("github_repo_dir", "")
        if not github_url or not repo_dir:
            messagebox.showerror("Sem origem GitHub", "Este site não foi clonado do GitHub.", parent=self)
            return

        def log_cb(msg, color=None):
            self.after(0, lambda: self.log_panel.append(msg, color))

        log_cb("[🔄] Iniciando Pull & Rebuild...", "cyan")

        def _run():
            from network.utils import clone_or_pull_repo, detect_and_build
            ok, dest = clone_or_pull_repo(github_url, log_cb)
            if ok:
                detect_and_build(dest, log_cb)
                self.after(0, lambda: log_cb("[✅] Pull & Rebuild concluído!", "green"))
        threading.Thread(target=_run, daemon=True).start()

    # ── Utilitários ──────────────────────────────────────────────────────────

    def _set_status(self, msg: str, color: str = "text2"):
        self.lbl_status.config(text=msg, fg=C.get(color, C["text2"]))
        self.after(6000, lambda: self.lbl_status.config(text="Pronto.", fg=C["text2"]))

    def _upd_run_count(self):
        n = sum(1 for i in self.servers.values() if i.running)
        self.lbl_run.config(text=f"● {n} servidor(es) ativo(s)" if n else "")

    def _tick_ip(self):
        ips = get_all_ips()
        self.lbl_ip.config(text="  ·  ".join(ips[:3]))

    def _bind_shortcuts(self):
        self.bind("<Control-n>", lambda e: self._add_site())
        self.bind("<Delete>",    lambda e: self._del_site())
        self.bind("<F5>",        lambda e: self._toggle_srv())
        self.bind("<F12>",       lambda e: self._run_diag())
        self.bind("<Control-q>", lambda e: self._on_close())
        self.bind("<Control-l>", lambda e: self._nav_to("logs"))

    def _on_close(self):
        ativos = [i for i in self.servers.values() if i.running]
        if ativos and not messagebox.askyesno(
            "Encerrar NoxHost",
            f"{len(ativos)} servidor(es) ativo(s).\nEncerrar tudo e sair?",
            parent=self
        ): return
        for port in list(self.servers.keys()):
            self._stop_server(port)
        save_cfg(self.sites)
        self.destroy()
