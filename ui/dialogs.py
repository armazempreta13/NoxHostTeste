"""
NoxHost — Diálogos
Fluent Design System · Windows 11 · Light Mode
"""
import io
import hashlib
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
from typing import Optional, Callable

from network.utils import get_all_ips, find_free_port, get_public_ip
from ui.theme import C, F
from ui.components import Btn, Separator


# ════════════════════════════════════════════════════════════════════════════
#  Utilitários internos
# ════════════════════════════════════════════════════════════════════════════

def _center(dlg: tk.Toplevel, parent: tk.Widget, w: int, h: int):
    parent.update_idletasks()
    px = parent.winfo_rootx() + parent.winfo_width()  // 2 - w // 2
    py = parent.winfo_rooty() + parent.winfo_height() // 2 - h // 2
    dlg.geometry(f"{w}x{h}+{px}+{py}")


def _section(parent, text: str):
    """Cabeçalho de seção leve estilo Fluent."""
    tk.Label(parent, text=text, bg=C["surface"],
             fg=C["text2"], font=F["small"], anchor="w").pack(
        fill="x", padx=20, pady=(14, 2))


def _entry(parent, var, show="") -> tk.Entry:
    """Campo de texto estilo Fluent (borda sutil, foco roxo)."""
    e = tk.Entry(
        parent, textvariable=var,
        bg=C["input_bg"], fg=C["text"],
        font=F["body"], relief="flat", bd=0,
        insertbackground=C["text"], show=show,
        highlightbackground=C["input_border"],
        highlightthickness=1,
        highlightcolor=C["input_focus"],
    )
    e.pack(fill="x", padx=20, pady=(2, 0), ipady=8)
    return e


def qr_ascii(text: str) -> str:
    try:
        import qrcode as _qr
        qr = _qr.QRCode(border=1, box_size=1,
                         error_correction=_qr.constants.ERROR_CORRECT_L)
        qr.add_data(text)
        qr.make(fit=True)
        buf = io.StringIO()
        qr.print_ascii(out=buf, invert=True)
        return buf.getvalue()
    except ImportError:
        bar   = "█" * (len(text) + 6)
        empty = "█" + " " * (len(text) + 4) + "█"
        mid   = f"█  {text}  █"
        return f"{bar}\n{empty}\n{mid}\n{empty}\n{bar}\n\n(pip install qrcode)"


# ════════════════════════════════════════════════════════════════════════════
#  _BaseDialog — base para todos os diálogos
# ════════════════════════════════════════════════════════════════════════════

class _BaseDialog(tk.Toplevel):
    def __init__(self, parent, title: str, width: int = 520, height: int = 600):
        super().__init__(parent)
        self.title(title)
        self.configure(bg=C["surface"])
        self.resizable(False, False)
        self.grab_set()
        self.transient(parent)
        _center(self, parent, width, height)

    def _footer(self, parent, cancel_cmd, ok_cmd, ok_text="Salvar", ok_style="accent"):
        Separator(parent).pack(fill="x")
        row = tk.Frame(parent, bg=C["surface"], padx=20, pady=14)
        row.pack(fill="x")
        Btn(row, "Cancelar", cmd=cancel_cmd, style="default").pack(side="right", padx=(6, 0))
        Btn(row, ok_text, cmd=ok_cmd, style=ok_style).pack(side="right")


# ════════════════════════════════════════════════════════════════════════════
#  QRWindow
# ════════════════════════════════════════════════════════════════════════════

class QRWindow(_BaseDialog):
    def __init__(self, parent, url: str, name: str):
        super().__init__(parent, f"Acesso — {name}", width=480, height=500)
        self.result = None

        # Cabeçalho
        hdr = tk.Frame(self, bg=C["surface"], padx=20, pady=16)
        hdr.pack(fill="x")
        tk.Label(hdr, text="Como acessar este site", bg=C["surface"],
                 fg=C["text"], font=F["title"]).pack(side="left")
        Separator(self).pack(fill="x")

        # QR
        qr_txt = qr_ascii(url)
        qr_frame = tk.Frame(self, bg=C["surface"], padx=20, pady=10)
        qr_frame.pack()
        tk.Label(qr_frame, text=qr_txt, bg="white", fg="black",
                 font=("Courier New", 6), padx=8, pady=8,
                 justify="left", relief="solid", bd=1).pack()

        # URL
        url_row = tk.Frame(self, bg=C["surface"], padx=20, pady=6)
        url_row.pack(fill="x")
        tk.Label(url_row, text="URL de acesso:", bg=C["surface"],
                 fg=C["text2"], font=F["small"]).pack(anchor="w")
        row2 = tk.Frame(url_row, bg=C["surface"])
        row2.pack(fill="x", pady=(4, 0))
        var = tk.StringVar(value=url)
        tk.Entry(row2, textvariable=var, state="readonly",
                 readonlybackground=C["surface_alt"], fg=C["accent_text"],
                 font=F["body"], relief="flat", bd=0,
                 highlightbackground=C["border"], highlightthickness=1,
                 width=44).pack(side="left", fill="x", expand=True, ipady=7)
        Btn(row2, "Copiar", cmd=lambda: self._copy(url), style="accent").pack(side="right", padx=(6, 0))

        Separator(self).pack(fill="x", pady=(10, 0))
        Btn(self, "  Fechar  ", cmd=self.destroy, style="default").pack(pady=14)

        self.wait_window()

    def _copy(self, text: str):
        self.clipboard_clear()
        self.clipboard_append(text)
        self.title("Copiado! ✓")
        self.after(1500, lambda: self.title("Acesso"))


# ════════════════════════════════════════════════════════════════════════════
#  SiteDialog — Adicionar / Editar Site
# ════════════════════════════════════════════════════════════════════════════

class SiteDialog(_BaseDialog):
    def __init__(self, parent, site: Optional[dict] = None):
        editing = site is not None
        super().__init__(parent,
                         title="Editar Site" if editing else "Adicionar Site",
                         width=540, height=620)
        self.result: Optional[dict] = None
        self._orig = site or {}
        self._build(editing)
        self.wait_window()

    def _build(self, editing: bool):
        # Título
        hdr = tk.Frame(self, bg=C["surface"], padx=20, pady=16)
        hdr.pack(fill="x")
        title = "Editar Site" if editing else "Adicionar Site"
        tk.Label(hdr, text=title, bg=C["surface"],
                 fg=C["text"], font=F["title"]).pack(side="left")
        Separator(self).pack(fill="x")

        # Corpo (scrollável)
        scroll = tk.Frame(self, bg=C["surface"])
        scroll.pack(fill="both", expand=True)

        # ── Nome ─────────────────────────────────────────────────────────
        _section(scroll, "Nome do site")
        self.v_name = tk.StringVar(value=self._orig.get("name", ""))
        _entry(scroll, self.v_name)

        # ── Pasta ─────────────────────────────────────────────────────────
        _section(scroll, "Pasta raiz do site")
        self.v_path = tk.StringVar(value=self._orig.get("path", ""))
        row_path = tk.Frame(scroll, bg=C["surface"])
        row_path.pack(fill="x", padx=20, pady=(2, 0))
        entry_path = tk.Entry(
            row_path, textvariable=self.v_path,
            bg=C["input_bg"], fg=C["text"], font=F["body"],
            relief="flat", bd=0, insertbackground=C["text"],
            highlightbackground=C["input_border"], highlightthickness=1,
            highlightcolor=C["input_focus"]
        )
        entry_path.pack(side="left", fill="x", expand=True, ipady=8)
        Btn(row_path, "Procurar", cmd=self._pick_dir, style="accent").pack(side="right", padx=(6, 0))

        self.lbl_path_hint = tk.Label(scroll, text="", bg=C["surface"],
                                       fg=C["text3"], font=F["tiny"], anchor="w")
        self.lbl_path_hint.pack(fill="x", padx=20, pady=(2, 0))
        self.v_path.trace_add("write", lambda *_: self.after(150, self._validate_path))

        # ── Porta ─────────────────────────────────────────────────────────
        _section(scroll, "Porta")
        port_row = tk.Frame(scroll, bg=C["surface"])
        port_row.pack(fill="x", padx=20, pady=(2, 0))
        self.v_port = tk.StringVar(value=str(self._orig.get("port", find_free_port())))
        tk.Entry(
            port_row, textvariable=self.v_port, width=8,
            bg=C["input_bg"], fg=C["text"], font=F["body"],
            relief="flat", bd=0, insertbackground=C["text"],
            highlightbackground=C["input_border"], highlightthickness=1,
            highlightcolor=C["input_focus"]
        ).pack(side="left", ipady=8)
        Btn(port_row, "Auto", cmd=self._auto_port, style="ghost").pack(side="left", padx=(6, 0))
        self.lbl_port_hint = tk.Label(
            port_row, text=f"→  http://{get_public_ip()}:<porta>",
            bg=C["surface"], fg=C["text3"], font=F["small"])
        self.lbl_port_hint.pack(side="left", padx=(10, 0))
        self.v_port.trace_add("write", lambda *_: self.after(100, self._update_port_hint))

        # ── Opções ────────────────────────────────────────────────────────
        Separator(scroll).pack(fill="x", padx=20, pady=(14, 0))
        _section(scroll, "Opções")

        opts_frame = tk.Frame(scroll, bg=C["surface"], padx=20)
        opts_frame.pack(fill="x", pady=(4, 0))

        self.v_upnp  = tk.BooleanVar(value=self._orig.get("upnp",  True))
        self.v_cors  = tk.BooleanVar(value=self._orig.get("cors",  True))
        self.v_gzip  = tk.BooleanVar(value=self._orig.get("gzip",  True))
        self.v_https = tk.BooleanVar(value=self._orig.get("https", False))
        self.v_auth  = tk.BooleanVar(value=self._orig.get("auth_enabled", False))

        checks = [
            (self.v_upnp,  "Mapear porta no roteador (UPnP)"),
            (self.v_cors,  "CORS habilitado"),
            (self.v_gzip,  "Compressão Gzip"),
            (self.v_https, "HTTPS (self-signed, requer OpenSSL)"),
        ]
        for var, lbl in checks:
            tk.Checkbutton(
                opts_frame, text=lbl, variable=var,
                bg=C["surface"], fg=C["text"], selectcolor=C["accent_l"],
                activebackground=C["surface"], activeforeground=C["text"],
                font=F["body"], cursor="hand2",
            ).pack(anchor="w", pady=2)

        # Auth
        auth_chk = tk.Checkbutton(
            opts_frame, text="Exigir autenticação (usuário e senha)",
            variable=self.v_auth, command=self._toggle_auth,
            bg=C["surface"], fg=C["text"], selectcolor=C["accent_l"],
            activebackground=C["surface"], activeforeground=C["text"],
            font=F["body"], cursor="hand2",
        )
        auth_chk.pack(anchor="w", pady=2)

        self.auth_frame = tk.Frame(scroll, bg=C["surface"])
        self.auth_frame.pack(fill="x")
        _section(self.auth_frame, "Usuário")
        self.v_user = tk.StringVar(value=self._orig.get("auth_user", ""))
        _entry(self.auth_frame, self.v_user)
        _section(self.auth_frame, "Senha  (deixe em branco para manter)")
        self.v_pass = tk.StringVar()
        _entry(self.auth_frame, self.v_pass, show="●")
        self._toggle_auth()

        self._footer(self, self.destroy, self._save)

    def _pick_dir(self):
        initial = self.v_path.get() if Path(self.v_path.get()).is_dir() else str(Path.home())
        d = filedialog.askdirectory(title="Pasta do site",
                                    initialdir=initial, mustexist=True, parent=self)
        if d:
            self.v_path.set(d)
            if not self.v_name.get():
                self.v_name.set(Path(d).name)
            self._validate_path()

    def _validate_path(self):
        p_str = self.v_path.get().strip()
        if not p_str:
            self.lbl_path_hint.config(text="", fg=C["text3"]); return
        p = Path(p_str)
        if not p.is_dir():
            self.lbl_path_hint.config(text="⚠  Pasta não encontrada", fg=C["yellow"]); return
        try:
            items = list(p.iterdir())
        except PermissionError:
            self.lbl_path_hint.config(text="⚠  Sem permissão de leitura", fg=C["yellow"]); return
        has_index = any(i.name.lower() == "index.html" for i in items)
        txt = f"✔  {len(items)} arquivo(s)"
        txt += "  ·  index.html encontrado" if has_index else "  ·  ⚠ Nenhum index.html"
        self.lbl_path_hint.config(text=txt, fg=C["green"] if has_index else C["yellow"])

    def _auto_port(self):
        self.v_port.set(str(find_free_port()))

    def _update_port_hint(self):
        port = self.v_port.get()
        ip   = get_public_ip()
        self.lbl_port_hint.config(
            text=f"→  http://{ip}:{port}" if port.isdigit() else f"→  http://{ip}:<porta>"
        )

    def _toggle_auth(self):
        state = "normal" if self.v_auth.get() else "disabled"
        for w in self._all_children(self.auth_frame):
            try: w.configure(state=state)
            except Exception: pass

    @staticmethod
    def _all_children(w):
        result = list(w.winfo_children())
        for c in list(result):
            result.extend(SiteDialog._all_children(c))
        return result

    def _save(self):
        name = self.v_name.get().strip()
        path = self.v_path.get().strip()
        port = self.v_port.get().strip()

        if not name:
            messagebox.showerror("Campo obrigatório", "Informe o nome do site.", parent=self); return
        if not path:
            messagebox.showerror("Campo obrigatório", "Selecione a pasta do site.", parent=self); return
        p = Path(path)
        if not p.is_dir():
            messagebox.showerror("Pasta inválida", f"Pasta não encontrada:\n{path}", parent=self); return
        if not port.isdigit() or not (1 <= int(port) <= 65535):
            messagebox.showerror("Porta inválida", "Use um número entre 1 e 65535.", parent=self); return

        cfg = {
            **self._orig,
            "name":         name,
            "path":         str(p.resolve()),
            "port":         int(port),
            "upnp":         self.v_upnp.get(),
            "https":        self.v_https.get(),
            "cors":         self.v_cors.get(),
            "gzip":         self.v_gzip.get(),
            "auth_enabled": self.v_auth.get(),
            "auth_user":    self.v_user.get().strip() if self.v_auth.get() else "",
        }
        if self.v_pass.get():
            cfg["auth_pass_hash"] = hashlib.sha256(self.v_pass.get().encode()).hexdigest()
        elif "auth_pass_hash" not in cfg:
            cfg["auth_pass_hash"] = ""

        self.result = cfg
        self.destroy()


# ════════════════════════════════════════════════════════════════════════════
#  GitHubDialog — Clonar do GitHub
# ════════════════════════════════════════════════════════════════════════════

class GitHubDialog(_BaseDialog):
    def __init__(self, parent, log_cb: Optional[Callable] = None):
        super().__init__(parent, "Clonar do GitHub", width=560, height=560)
        self.result: Optional[dict] = None
        self._log_cb = log_cb
        self._build()
        self.wait_window()

    def _build(self):
        # Header
        hdr = tk.Frame(self, bg=C["surface"], padx=20, pady=16)
        hdr.pack(fill="x")
        tk.Label(hdr, text="Clonar repositório do GitHub",
                 bg=C["surface"], fg=C["text"], font=F["title"]).pack(side="left")
        Separator(self).pack(fill="x")

        # ── Campos ────────────────────────────────────────────────────────
        _section(self, "URL do repositório")
        self.v_url = tk.StringVar()
        url_entry = _entry(self, self.v_url)
        url_entry.focus_set()
        tk.Label(self, text="  Ex: https://github.com/usuario/meu-portfolio",
                 bg=C["surface"], fg=C["text3"], font=F["tiny"]).pack(anchor="w", padx=20)

        _section(self, "Nome do site  (opcional — detectado automaticamente)")
        self.v_name = tk.StringVar()
        _entry(self, self.v_name)

        _section(self, "Porta")
        port_row = tk.Frame(self, bg=C["surface"])
        port_row.pack(fill="x", padx=20, pady=(2, 0))
        self.v_port = tk.StringVar(value=str(find_free_port()))
        tk.Entry(
            port_row, textvariable=self.v_port, width=8,
            bg=C["input_bg"], fg=C["text"], font=F["body"],
            relief="flat", bd=0, insertbackground=C["text"],
            highlightbackground=C["input_border"], highlightthickness=1,
            highlightcolor=C["input_focus"]
        ).pack(side="left", ipady=8)
        Btn(port_row, "Auto",
            cmd=lambda: self.v_port.set(str(find_free_port())),
            style="ghost").pack(side="left", padx=(6, 0))

        # Opções rápidas
        Separator(self).pack(fill="x", padx=20, pady=(14, 0))
        opts_f = tk.Frame(self, bg=C["surface"], padx=20)
        opts_f.pack(fill="x", pady=(6, 0))
        self.v_cors = tk.BooleanVar(value=True)
        self.v_gzip = tk.BooleanVar(value=True)
        self.v_upnp = tk.BooleanVar(value=True)
        for var, txt in [(self.v_upnp, "UPnP"), (self.v_cors, "CORS"), (self.v_gzip, "Gzip")]:
            tk.Checkbutton(
                opts_f, text=txt, variable=var,
                bg=C["surface"], fg=C["text"], selectcolor=C["accent_l"],
                activebackground=C["surface"], font=F["body"], cursor="hand2"
            ).pack(side="left", padx=(0, 16))

        # Log de progresso
        Separator(self).pack(fill="x", padx=20, pady=(10, 0))
        self.log_txt = tk.Text(
            self, bg=C["surface_alt"], fg=C["text2"], font=F["mono"],
            relief="flat", bd=0, height=5, state="disabled",
            padx=10, pady=6,
            highlightbackground=C["border"], highlightthickness=1,
        )
        self.log_txt.pack(fill="x", padx=20, pady=(6, 0))
        self.log_txt.tag_config("green",  foreground=C["green"])
        self.log_txt.tag_config("red",    foreground=C["red"])
        self.log_txt.tag_config("cyan",   foreground=C["info"])
        self.log_txt.tag_config("yellow", foreground=C["yellow"])

        # Footer
        self.btn_clone = None
        Separator(self).pack(fill="x", pady=(10, 0))
        row = tk.Frame(self, bg=C["surface"], padx=20, pady=14)
        row.pack(fill="x")
        Btn(row, "Cancelar", cmd=self.destroy, style="default").pack(side="right", padx=(6, 0))
        self.btn_clone = Btn(row, "Clonar", cmd=self._start_clone, style="accent")
        self.btn_clone.pack(side="right")

    def _write_log(self, msg: str, color: str = "default"):
        self.log_txt.configure(state="normal")
        tag = color if color in ("green", "red", "cyan", "yellow") else None
        self.log_txt.insert("end", msg + "\n", tag or ())
        self.log_txt.see("end")
        self.log_txt.configure(state="disabled")
        if self._log_cb:
            self._log_cb(msg, color)

    def _start_clone(self):
        url = self.v_url.get().strip()
        if not url:
            messagebox.showerror("URL obrigatória", "Informe a URL do repositório.", parent=self); return
        port = self.v_port.get().strip()
        if not port.isdigit() or not (1 <= int(port) <= 65535):
            messagebox.showerror("Porta inválida", "Use um número entre 1 e 65535.", parent=self); return
        self.btn_clone.config(text="Clonando...", state="disabled")
        threading.Thread(target=self._do_clone, args=(url,), daemon=True).start()

    def _do_clone(self, url: str):
        from network.utils import clone_or_pull_repo, detect_and_build

        def log(msg, color="cyan"):
            self.after(0, lambda: self._write_log(msg, color))

        ok, dest = clone_or_pull_repo(url, log_cb=log)
        if not ok:
            log(f"❌ Falha: {dest}", "red")
            self.after(0, lambda: self.btn_clone.config(text="Clonar", state="normal"))
            return

        ok2, serve_dir = detect_and_build(dest, log_cb=log)
        if not ok2:
            log(f"❌ Build falhou: {serve_dir}", "red")
            self.after(0, lambda: self.btn_clone.config(text="Clonar", state="normal"))
            return

        repo_name = url.rstrip("/").split("/")[-1].replace(".git", "")
        name = self.v_name.get().strip() or repo_name

        self.result = {
            "name":           name,
            "path":           serve_dir,
            "port":           int(self.v_port.get()),
            "upnp":           self.v_upnp.get(),
            "cors":           self.v_cors.get(),
            "gzip":           self.v_gzip.get(),
            "https":          False,
            "auth_enabled":   False,
            "auth_user":      "",
            "auth_pass_hash": "",
            "github_url":     url,
            "github_repo_dir": dest,
        }
        log(f"✅ Pronto! '{name}' em {serve_dir}", "green")
        self.after(900, self.destroy)
