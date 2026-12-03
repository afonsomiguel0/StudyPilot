"""Arranca o StudyPilot com um clique (botão ▶ "Run Python File" do VS Code).

1. Cria o ambiente virtual .venv (só da primeira vez).
2. Instala as dependências de requirements.txt (só quando o ficheiro muda).
3. Cria o .env a partir do .env.example, se não existir (extrator por regras, sem chave).
4. Arranca a API (http://127.0.0.1:8000) e a interface (http://localhost:8501).
5. Se a base de dados estiver vazia, carrega os dados de demonstração.
6. Abre a interface no browser.

Para parar: clicar no ícone do caixote do lixo do terminal, ou Ctrl+C.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
import venv
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV = ROOT / ".venv"
PY = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
API_URL = "http://127.0.0.1:8000"
UI_URL = "http://localhost:8501"


def step(text: str) -> None:
    print(f"\n=== {text}", flush=True)


def ensure_venv() -> None:
    if PY.exists():
        return
    step(f"A criar o ambiente virtual .venv com Python {sys.version.split()[0]}")
    venv.EnvBuilder(with_pip=True).create(VENV)


def ensure_requirements() -> None:
    requirements = ROOT / "requirements.txt"
    marker = VENV / ".requirements.sha256"
    digest = hashlib.sha256(requirements.read_bytes()).hexdigest()
    if marker.exists() and marker.read_text() == digest:
        return
    step("A instalar as dependências (pode demorar alguns minutos da primeira vez)")
    subprocess.check_call(
        [str(PY), "-m", "pip", "install", "--disable-pip-version-check", "-r", str(requirements)], cwd=ROOT
    )
    marker.write_text(digest)


def ensure_env() -> None:
    env = ROOT / ".env"
    if not env.exists():
        shutil.copy(ROOT / ".env.example", env)
        step(".env criado a partir de .env.example (extrator por regras, sem chave de API)")


def wait_for(url: str, timeout: float = 60) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2):
                return True
        except OSError:
            time.sleep(0.5)
    return False


def main() -> None:
    os.chdir(ROOT)
    ensure_venv()
    ensure_requirements()
    ensure_env()

    step("A arrancar a API (FastAPI) em " + API_URL)
    api = subprocess.Popen([str(PY), "-m", "uvicorn", "app.api.main:app", "--port", "8000"], cwd=ROOT)
    if not wait_for(API_URL + "/api/health"):
        api.terminate()
        sys.exit("A API não arrancou. Veja as mensagens acima.")

    with urllib.request.urlopen(API_URL + "/api/projects") as response:
        if not json.load(response):
            step("Base de dados vazia: a carregar os dados de demonstração")
            subprocess.call([str(PY), "scripts/seed_demo.py"], cwd=ROOT)

    step("A arrancar a interface (Streamlit) em " + UI_URL)
    ui = subprocess.Popen(
        [
            str(PY),
            "-m",
            "streamlit",
            "run",
            "app/ui/streamlit_app.py",
            "--server.headless",
            "true",
            "--server.port",
            "8501",
            "--browser.gatherUsageStats",
            "false",
        ],
        cwd=ROOT,
    )
    if wait_for(UI_URL):
        webbrowser.open(UI_URL)
        step(f"StudyPilot a funcionar: {UI_URL}  (API: {API_URL}/docs). Para parar: Ctrl+C ou fechar o terminal.")

    try:
        while api.poll() is None and ui.poll() is None:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        for process in (ui, api):
            if process.poll() is None:
                process.terminate()


if __name__ == "__main__":
    main()
