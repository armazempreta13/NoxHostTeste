import os
import sys
import subprocess
from pathlib import Path

def print_step(msg):
    print(f"\n\033[96m>>> {msg}\033[0m")

def main():
    os.system("color")  # Permite cores no terminal do Windows
    print_step("Preparando ambiente de Build do NoxHost...")

    # 1. Instalar dependencias de build
    print_step("Instalando PyInstaller...")
    subprocess.run([sys.executable, "-m", "pip", "install", "pyinstaller"], check=True)

    # 2. Caminhos
    project_dir = Path(__file__).resolve().parent
    main_script = project_dir / "main.py"
    icon_path   = project_dir / "img" / "icon.ico"
    
    if not icon_path.exists():
        # Fallback sem icone
        icon_path = None

    # 3. Comando do PyInstaller
    print_step("Gerando Executavel (NoxHost.exe)... Isso pode levar de 1 a 3 minutos.")
    
    cmd = [
        "pyinstaller",
        "--noconfirm",
        "--onefile",       # Empacota TUDO num unico .exe
        "--windowed",      # Nao abre o console (prompt negro) atras do app
        "--name", "NoxHost",
        "--add-data", f"ui;ui",           # Inclui pasta UI
        "--add-data", f"img;img",         # Inclui pasta IMG
        "--add-data", f"network;network", # Inclui network
        "--add-data", f"core;core",       # Inclui core
    ]
    
    if icon_path:
        cmd.extend(["--icon", str(icon_path)])
        
    cmd.append(str(main_script))
    
    # 4. Executa build
    result = subprocess.run(cmd, cwd=project_dir)
    
    if result.returncode == 0:
        print_step("BUILD CONCLUIDO COM SUCESSO! 🎉")
        dist_folder = project_dir / "dist"
        exe_path = dist_folder / "NoxHost.exe"
        print(f"\nSeu executavel standalone foi gerado em:")
        print(f"-> {exe_path}")
        print("\nVoce pode enviar apenas o NoxHost.exe para qualquer pessoa.")
        print("Ela NAO precisa ter Python instalado! Basta dar dois cliques e rodar.")
        
        # Abre a pasta dist no Windows Explorer
        if os.name == 'nt':
            os.startfile(dist_folder)
    else:
        print_step("Falha no Build. Verifique os erros acima.")

if __name__ == "__main__":
    main()
