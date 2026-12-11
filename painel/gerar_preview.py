"""Gera preview_exemplo.html: template + exemplo_dados.json, com CSS e JS embutidos."""
import json
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))

from monitor_prefeito import painel  # noqa: E402


def montar(dados: dict) -> str:
    html = (AQUI / "template.html").read_text(encoding="utf-8")
    return painel.montar_html(html, dados, AQUI)


def main() -> None:
    dados = json.loads((AQUI / "exemplo_dados.json").read_text(encoding="utf-8"))
    saida = AQUI / "preview_exemplo.html"
    saida.write_text(montar(dados), encoding="utf-8")
    print(f"Gerado: {saida}")


if __name__ == "__main__":
    main()
