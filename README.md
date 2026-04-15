# 🚀 NoxHost

**Servidor web local com interface gráfica moderna — hospede seus sites com um clique.**

<p align="center">
  <img src="img/logonoxhost.png" alt="NoxHost Logo" width="280">
</p>

---

## ✨ Features

| Feature | Descrição |
|---------|-----------|
| 🖥️ **Interface Nativa** | UI moderna em HTML/CSS/JS com pywebview (Fluent Design) |
| 📁 **Drag & Drop** | Arraste pastas para hospedar sites instantaneamente |
| 🔒 **HTTPS Automático** | Certificados SSL gerados automaticamente |
| 🌐 **Túnel Público** | Exponha seu servidor via localtunnel |
| 📊 **Analytics** | Painel de estatísticas com requests, bandwidth e status codes |
| 🔄 **Auto-Update** | Verificação automática de atualizações via GitHub Releases |
| 🛡️ **Rate Limiting** | Proteção contra abuso com bloqueio automático de IPs |
| 📦 **Templates** | Crie projetos a partir de templates (HTML, React, Vue, etc.) |
| 🔍 **Diagnósticos** | Teste completo de conectividade, DNS, SSL e portas |
| 👁️ **File Watcher** | Rebuild automático quando arquivos são alterados |
| 🔌 **UPnP** | Abertura automática de porta no roteador |
| 📱 **QR Code** | Compartilhe URLs via QR Code |
| 🗂️ **System Tray** | Minimize para a bandeja do sistema |
| 🔐 **Autenticação** | Proteja sites com usuário e senha |
| 💾 **Backup Automático** | Backups automáticos de configuração |

## 📋 Requisitos

- **Python 3.10+**
- **Node.js 18+** (para projetos Node.js/React/Vue)
- **Windows 10/11** (suporte principal)

## 🚀 Instalação

```bash
# Clone o repositório
git clone https://github.com/armazempreta13/NoxHostTeste.git
cd NoxHostTeste

# Instale as dependências
pip install -r requirements.txt

# Execute
python main.py
```

## 📁 Estrutura do Projeto

```
NoxHost/
├── main.py              # Ponto de entrada — inicializa pywebview + tray
├── requirements.txt     # Dependências Python
├── build_exe.py         # Script para gerar .exe com PyInstaller
│
├── core/                # Lógica principal
│   ├── config.py        # Gerenciamento de configuração (JSON)
│   ├── handler.py       # HTTP Request Handler customizado
│   ├── server_instance.py  # Instância do servidor HTTP/HTTPS
│   ├── analytics.py     # Sistema de analytics e estatísticas
│   ├── diagnostics.py   # Diagnósticos de rede e servidor
│   ├── health.py        # Health check e monitoramento
│   ├── templates.py     # Sistema de templates de projeto
│   ├── updater.py       # Auto-update via GitHub Releases
│   └── watcher.py       # File watcher para rebuild automático
│
├── network/             # Utilitários de rede
│   ├── utils.py         # IPs, portas, UPnP, clone/build
│   └── ssl_tools.py     # Geração de certificados SSL
│
├── ui/                  # Interface do usuário
│   ├── api.py           # Bridge Python ↔ JavaScript (pywebview)
│   ├── app.html         # Interface completa (HTML/CSS/JS)
│   ├── app.py           # Gerador de UI (legado)
│   ├── components.py    # Componentes de UI
│   ├── dialogs.py       # Diálogos e modais
│   └── theme.py         # Tema e versão do app
│
└── img/                 # Recursos visuais
    ├── icon.ico
    ├── logoapenasimagem.png
    └── logonoxhost.png
```

## 🔄 Sistema de Auto-Update

O NoxHost verifica automaticamente se há atualizações disponíveis no GitHub Releases.

Quando uma nova versão é encontrada:
1. 📋 Mostra o **changelog** detalhado (novidades, correções, mudanças)
2. 🔢 Exibe a **versão atual** vs **versão nova**
3. ✅ Pede **confirmação** do usuário antes de atualizar
4. 📥 Baixa o arquivo de atualização em background com barra de progresso
5. 🚀 Abre o instalador automaticamente

## 📄 Licença

MIT License — use livremente.

---

<p align="center">
  <b>NoxHost v5.0.0</b> — Feito com 💜
</p>
