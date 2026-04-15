import platform

APP_TITLE   = "NoxHost"
APP_VERSION = "5.0.1"

# ── Fluent Design — Windows 11 Light Mode ───────────────────────────────────
C = {
    # Backgrounds
    "bg":           "#F3F3F3",   # Fundo principal (mica-like)
    "surface":      "#FFFFFF",   # Superfície de cards/painéis
    "surface_alt":  "#F9F9F9",   # Superfície alternada
    "sidebar":      "#EEEEEE",   # Sidebar esquerda
    "titlebar":     "#FAFAFA",   # Barra de título

    # Cards e painéis
    "card":         "#FFFFFF",
    "card_h":       "#F0F0F0",   # Hover
    "card_sel":     "#EDE9FE",   # Selecionado (roxo muito suave)
    "card_border":  "#E0E0E0",   # Borda dos cards

    # Accent roxo (ÚNICO destaque)
    "accent":       "#7C3AED",   # Roxo NoxHost
    "accent_l":     "#EDE9FE",   # Roxo claro (fundo de destaque)
    "accent_d":     "#5B21B6",   # Roxo escuro (hover)
    "accent_text":  "#5B21B6",   # Texto com accent

    # Status
    "green":        "#16A34A",
    "green_bg":     "#DCFCE7",
    "red":          "#DC2626",
    "red_bg":       "#FEE2E2",
    "yellow":       "#D97706",
    "yellow_bg":    "#FEF3C7",
    "info":         "#0284C7",
    "info_bg":      "#E0F2FE",

    # Texto
    "text":         "#1C1C1C",   # Texto principal
    "text2":        "#5C5C5C",   # Texto secundário
    "text3":        "#9E9E9E",   # Placeholder / desabilitado
    "text_inv":     "#FFFFFF",   # Texto sobre accent

    # Bordas e separadores
    "border":       "#E0E0E0",
    "border_dark":  "#C8C8C8",
    "separator":    "#EBEBEB",

    # Interativos
    "btn_hover":    "#E8E8E8",
    "input_bg":     "#FFFFFF",
    "input_border": "#C8C8C8",
    "input_focus":  "#7C3AED",
}

# ── Fontes Segoe UI (Windows 11) ────────────────────────────────────────────
_UI   = "Segoe UI"
_MONO = "Consolas"

F = {
    "display": (_UI,   20, "bold"),    # Títulos grandes
    "title":   (_UI,   14, "bold"),    # Título de janela/seção
    "head":    (_UI,   11, "bold"),    # Cabeçalho de painel
    "body":    (_UI,   10),            # Texto normal
    "body_b":  (_UI,   10, "bold"),    # Texto negrito
    "small":   (_UI,    9),            # Texto pequeno
    "tiny":    (_UI,    8),            # Texto minúsculo
    "mono":    (_MONO,  9),            # Código / logs
    "badge":   (_UI,    8, "bold"),    # Badge labels
    "caption": (_UI,    9),            # Legendas
}
