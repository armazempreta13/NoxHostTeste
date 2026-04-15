import tkinter as tk
from tkinter import ttk
from ui.theme import C, F


# ══════════════════════════════════════════════════════════════════════════════
#  Btn — Botão estilo Fluent Design Windows 11
# ══════════════════════════════════════════════════════════════════════════════
class Btn(tk.Button):
    """Botão padrão Fluent — borda sutil, hover cinza."""
    def __init__(self, parent, text, cmd=None, style="default", pad=(14, 6), **kw):
        styles = {
            "default":  {"bg": C["surface"],   "fg": C["text"],     "border": C["border_dark"]},
            "accent":   {"bg": C["accent"],     "fg": C["text_inv"], "border": C["accent_d"]},
            "danger":   {"bg": C["red_bg"],     "fg": C["red"],      "border": C["red"]},
            "ghost":    {"bg": C["bg"],         "fg": C["text2"],    "border": C["border"]},
        }
        s = styles.get(style, styles["default"])
        self._bg     = s["bg"]
        self._fg     = s["fg"]
        self._style  = style

        super().__init__(
            parent, text=text, command=cmd,
            bg=self._bg, fg=self._fg,
            activebackground=C["accent"] if style == "accent" else C["btn_hover"],
            activeforeground=C["text_inv"] if style == "accent" else C["text"],
            relief="flat", bd=1,
            highlightbackground=s["border"],
            highlightthickness=1,
            highlightcolor=C["accent"],
            padx=pad[0], pady=pad[1],
            font=F["body"], cursor="hand2", **kw
        )
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)

    def _on_enter(self, _):
        if self._style == "accent":
            self.config(bg=C["accent_d"])
        else:
            self.config(bg=C["btn_hover"])

    def _on_leave(self, _):
        self.config(bg=self._bg)


# ══════════════════════════════════════════════════════════════════════════════
#  IconBtn — Botão ícone pequeno (toolbar)
# ══════════════════════════════════════════════════════════════════════════════
class IconBtn(tk.Button):
    def __init__(self, parent, text, cmd=None, tooltip="", **kw):
        super().__init__(
            parent, text=text, command=cmd,
            bg=C["surface"], fg=C["text2"],
            activebackground=C["btn_hover"], activeforeground=C["text"],
            relief="flat", bd=0,
            padx=8, pady=4,
            font=F["body"], cursor="hand2", **kw
        )
        self.bind("<Enter>", lambda e: self.config(bg=C["btn_hover"]))
        self.bind("<Leave>", lambda e: self.config(bg=C["surface"]))


# ══════════════════════════════════════════════════════════════════════════════
#  SideNavItem — item da barra lateral (estilo Windows 11)
# ══════════════════════════════════════════════════════════════════════════════
class SideNavItem(tk.Frame):
    def __init__(self, parent, icon: str, label: str, active=False, cmd=None, **kw):
        super().__init__(parent, bg=C["sidebar"], cursor="hand2", **kw)
        self._active = active
        self._cmd    = cmd
        self._icon_lbl = None
        self._text_lbl = None
        self._bar      = None
        self._build(icon, label)
        self._set_active(active)

    def _build(self, icon: str, label: str):
        # Barra de indicação à esquerda
        self._bar = tk.Frame(self, bg=C["sidebar"], width=3)
        self._bar.pack(side="left", fill="y", padx=(4, 0))

        inner = tk.Frame(self, bg=self.cget("bg"), padx=6, pady=8)
        inner.pack(fill="x", expand=True)

        self._icon_lbl = tk.Label(inner, text=icon, bg=inner.cget("bg"),
                                  fg=C["text2"], font=(F["body"][0], 14))
        self._icon_lbl.pack(side="left", padx=(0, 8))

        self._text_lbl = tk.Label(inner, text=label, bg=inner.cget("bg"),
                                  fg=C["text2"], font=F["body"], anchor="w")
        self._text_lbl.pack(side="left", fill="x", expand=True)

        for w in (self, inner, self._icon_lbl, self._text_lbl, self._bar):
            w.bind("<Button-1>", lambda e: self._cmd and self._cmd())
            w.bind("<Enter>",    self._on_enter)
            w.bind("<Leave>",    self._on_leave)

    def _on_enter(self, _):
        if not self._active:
            bg = C["card_h"]
            self.config(bg=bg)
            for w in self.winfo_children():
                try: w.config(bg=bg)
                except Exception: pass

    def _on_leave(self, _):
        self._set_active(self._active)

    def set_active(self, active: bool):
        self._active = active
        self._set_active(active)

    def _set_active(self, active: bool):
        bg   = C["card_sel"]  if active else C["sidebar"]
        fg   = C["accent"]    if active else C["text2"]
        bar  = C["accent"]    if active else C["sidebar"]

        self.config(bg=bg)
        self._bar.config(bg=bar)
        if self._icon_lbl:
            self._icon_lbl.config(bg=bg, fg=fg if active else C["text2"])
        if self._text_lbl:
            self._text_lbl.config(bg=bg, fg=C["text"] if active else C["text2"],
                                  font=(F["body"][0], F["body"][1], "bold") if active else F["body"])
        for w in self.winfo_children():
            if w not in (self._bar,):
                try: w.config(bg=bg)
                except Exception: pass


# ══════════════════════════════════════════════════════════════════════════════
#  Card — Container estilo Fluent (superfície branca com borda sutil)
# ══════════════════════════════════════════════════════════════════════════════
class Card(tk.Frame):
    def __init__(self, parent, padx=16, pady=12, **kw):
        super().__init__(parent, bg=C["card"], padx=padx, pady=pady,
                         highlightbackground=C["card_border"],
                         highlightthickness=1, **kw)


# ══════════════════════════════════════════════════════════════════════════════
#  Badge — Etiqueta de status estilo Fluent
# ══════════════════════════════════════════════════════════════════════════════
class Badge(tk.Label):
    STYLES = {
        "online":  (C["green"],  C["green_bg"]),
        "offline": (C["text3"],  C["surface_alt"]),
        "https":   (C["accent"], C["accent_l"]),
        "auth":    (C["yellow"], C["yellow_bg"]),
        "cors":    (C["text2"],  C["surface_alt"]),
        "gzip":    (C["text2"],  C["surface_alt"]),
        "error":   (C["red"],    C["red_bg"]),
        "info":    (C["info"],   C["info_bg"]),
    }

    def __init__(self, parent, text: str, style_key: str = "online"):
        fg, bg = self.STYLES.get(style_key, (C["text2"], C["surface_alt"]))
        super().__init__(
            parent, text=text,
            bg=bg, fg=fg,
            font=F["badge"],
            padx=6, pady=2,
        )


# ══════════════════════════════════════════════════════════════════════════════
#  SiteCard — Card de site na lista lateral (Fluent compacto)
# ══════════════════════════════════════════════════════════════════════════════
class SiteCard(tk.Frame):
    def __init__(self, parent, site: dict, running: bool, selected: bool,
                 on_click=None, on_double_click=None, **kw):

        bg = C["card_sel"] if selected else C["card"]
        super().__init__(parent, bg=bg, cursor="hand2",
                         highlightbackground=C["accent"] if selected else C["card_border"],
                         highlightthickness=1, **kw)

        port  = site.get("port", 0)
        proto = "https" if site.get("https") else "http"

        inner = tk.Frame(self, bg=bg, padx=12, pady=10)
        inner.pack(fill="x")

        # Linha 1: status dot + nome
        r1 = tk.Frame(inner, bg=bg)
        r1.pack(fill="x")
        dot_col = C["green"] if running else C["text3"]
        tk.Label(r1, text="●", bg=bg, fg=dot_col,
                 font=(F["small"][0], 9)).pack(side="left")
        tk.Label(r1, text=f"  {site.get('name', '—')}", bg=bg,
                 fg=C["text"], font=F["body_b"]).pack(side="left")

        # Linha 2: URL
        from network.utils import get_public_ip
        ip  = get_public_ip()
        url = f"{proto}://{ip}:{port}"
        tk.Label(inner, text=url, bg=bg,
                 fg=C["accent_text"] if running else C["text3"],
                 font=F["small"]).pack(anchor="w", pady=(2, 0))

        # Linha 3: Badges
        badges_f = tk.Frame(inner, bg=bg)
        badges_f.pack(anchor="w", pady=(4, 0))
        if running:
            Badge(badges_f, "Online",  "online").pack(side="left", padx=(0, 3))
        if site.get("https"):
            Badge(badges_f, "HTTPS",   "https").pack(side="left", padx=(0, 3))
        if site.get("auth_enabled"):
            Badge(badges_f, "Auth",    "auth").pack(side="left", padx=(0, 3))
        if site.get("cors"):
            Badge(badges_f, "CORS",    "cors").pack(side="left", padx=(0, 3))

        for w in self._all(self) + [self]:
            w.bind("<Button-1>",        lambda e: on_click and on_click())
            w.bind("<Double-Button-1>", lambda e: on_double_click and on_double_click())

    @staticmethod
    def _all(w):
        result = list(w.winfo_children())
        for c in list(result):
            result.extend(SiteCard._all(c))
        return result


# ══════════════════════════════════════════════════════════════════════════════
#  LogPanel — Painel de log com scroll (monoespaçado, fundo claro)
# ══════════════════════════════════════════════════════════════════════════════
class LogPanel(tk.Frame):
    _TAGS = {
        "green":  C["green"],
        "red":    C["red"],
        "yellow": C["yellow"],
        "cyan":   C["info"],
        "accent": C["accent"],
        "text3":  C["text3"],
    }

    def __init__(self, parent, **kw):
        super().__init__(parent, bg=C["surface"], **kw)

        self.txt = tk.Text(
            self, wrap="none",
            bg=C["surface"], fg=C["text"],
            font=F["mono"], relief="flat", bd=0,
            state="disabled", padx=10, pady=8,
            insertbackground=C["text"],
            selectbackground=C["accent_l"],
            selectforeground=C["text"],
        )
        sy = ttk.Scrollbar(self, orient="vertical",   command=self.txt.yview)
        sx = ttk.Scrollbar(self, orient="horizontal", command=self.txt.xview)
        self.txt.configure(yscrollcommand=sy.set, xscrollcommand=sx.set)

        for tag, color in self._TAGS.items():
            self.txt.tag_config(tag, foreground=color)
        self.txt.tag_config("default", foreground=C["text2"])

        self.txt.grid(row=0, column=0, sticky="nsew")
        sy.grid(row=0, column=1, sticky="ns")
        sx.grid(row=1, column=0, sticky="ew")
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)

    def append(self, msg: str, color: str = "default"):
        tag = color if color in self._TAGS else "default"
        self.txt.configure(state="normal")
        self.txt.insert("end", msg + "\n", tag)
        self.txt.see("end")
        self.txt.configure(state="disabled")

    def clear(self):
        self.txt.configure(state="normal")
        self.txt.delete("1.0", "end")
        self.txt.configure(state="disabled")


# ══════════════════════════════════════════════════════════════════════════════
#  Separator — linha divisória horizontal estilo Fluent
# ══════════════════════════════════════════════════════════════════════════════
class Separator(tk.Frame):
    def __init__(self, parent, **kw):
        super().__init__(parent, bg=C["separator"], height=1, **kw)


# ══════════════════════════════════════════════════════════════════════════════
#  SectionLabel — Cabeçalho de seção estilo Fluent
# ══════════════════════════════════════════════════════════════════════════════
class SectionLabel(tk.Label):
    def __init__(self, parent, text: str, **kw):
        super().__init__(parent, text=text,
                         bg=C["bg"], fg=C["text2"],
                         font=F["small"], anchor="w", **kw)
