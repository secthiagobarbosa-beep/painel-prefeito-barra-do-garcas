"""Gera preview_exemplo.html: template + exemplo_dados.json, com CSS e JS embutidos."""
import json
import re
from pathlib import Path

AQUI = Path(__file__).resolve().parent


def montar(dados: dict) -> str:
    html = (AQUI / "template.html").read_text(encoding="utf-8")
    html = re.sub(
        r'<link rel="stylesheet" href="([^"]+)">',
        lambda m: "<style>\n" + (AQUI / m.group(1)).read_text(encoding="utf-8") + "\n</style>",
        html,
    )
    html = re.sub(
        r'<script src="([^"]+)"></script>',
        lambda m: "<script>\n"
        + (AQUI / m.group(1)).read_text(encoding="utf-8").replace("</script", "<\\/script")
        + "\n</script>",
        html,
    )
    payload = json.dumps(dados, ensure_ascii=False).replace("<", "\\u003c")
    return html.replace("/*__DADOS__*/", payload)


def main() -> None:
    dados = json.loads((AQUI / "exemplo_dados.json").read_text(encoding="utf-8"))
    saida = AQUI / "preview_exemplo.html"
    saida.write_text(montar(dados), encoding="utf-8")
    print(f"Gerado: {saida}")


if __name__ == "__main__":
    main()
