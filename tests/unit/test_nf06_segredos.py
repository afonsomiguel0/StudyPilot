"""NF06 — Não guardar chaves de API ou segredos no repositório."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "data", "reports", "__pycache__", ".pytest_cache", ".ruff_cache"}
TEXT_SUFFIXES = {".py", ".md", ".txt", ".toml", ".yml", ".yaml", ".json", ".example", ".cfg", ".ini", ".mmd"}
SECRET_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9_\-]{20,}"),  # formato típico de chaves OpenAI e semelhantes
    re.compile(r"(?i)(api[_-]?key|secret|token)\s*[=:]\s*['\"]?[A-Za-z0-9_\-]{24,}"),
    re.compile(r"ghp_[A-Za-z0-9]{30,}"),  # token pessoal do GitHub
]


def _repository_text_files():
    for path in ROOT.rglob("*"):
        if any(part in SKIP_DIRS for part in path.relative_to(ROOT).parts):
            continue
        if path.is_file() and (path.suffix in TEXT_SUFFIXES or path.name in {".env.example", ".gitignore"}):
            yield path


def test_NF06_ficheiro_env_esta_no_gitignore():
    ignored = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert ".env" in [line.strip() for line in ignored]


def test_NF06_env_example_nao_tem_chave_real():
    text = (ROOT / ".env.example").read_text(encoding="utf-8")
    assert "LLM_API_KEY=replace_me" in text


def test_NF06_nenhum_ficheiro_do_repositorio_contem_segredos():
    found = [
        f"{path.relative_to(ROOT)}: {match.group(0)[:12]}…"
        for path in _repository_text_files()
        for pattern in SECRET_PATTERNS
        for match in pattern.finditer(path.read_text(encoding="utf-8", errors="ignore"))
    ]
    assert found == []
