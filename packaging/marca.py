"""Gera os ícones do app (PNG, favicon.ico e icone.svg) a partir de app/static/brand/simbolo.svg.

    python packaging/marca.py

Mudou o símbolo ou o verde da marca? Edite o simbolo.svg e rode de novo. Precisa do Playwright com Chromium
(requirements-e2e.txt), que desenha o SVG, e do Pillow (requirements-build.txt), que monta o .ico.
"""
from __future__ import annotations

import io
import re
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

MARCA = Path(__file__).resolve().parents[1] / "app" / "static" / "brand"
PNGS = {"favicon-16.png": 16, "favicon-32.png": 32, "icon-192.png": 192, "icon-512.png": 512}
ICO = (16, 24, 32, 48, 64, 128, 256)


def icone(raio: float = 0.225, escala: float = 0.62) -> str:
    """O símbolo branco num quadrado verde. raio e escala são frações do lado."""
    svg = (MARCA / "simbolo.svg").read_text(encoding="utf-8")
    verde = re.search(r'fill="(#[0-9a-f]{6})"', svg)[1]
    desenho = re.search(r' d="([^"]+)"', svg)[1]
    margem = 64 * (1 - escala) / 2
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" rx="{64 * raio:g}" fill="{verde}"/>'
            f'<path transform="translate({margem:g} {margem:g}) scale({escala:g})" fill="#fff" d="{desenho}"/></svg>')


def main() -> None:
    (MARCA / "icone.svg").write_text(icone() + "\n", encoding="utf-8", newline="\n")
    with sync_playwright() as p:
        navegador = p.chromium.launch()
        pagina = navegador.new_page()

        def png(lado: int, svg: str) -> bytes:
            pagina.set_viewport_size({"width": lado, "height": lado})
            pagina.set_content(f"<style>body{{margin:0}}svg{{display:block;width:{lado}px;height:{lado}px}}</style>{svg}")
            return pagina.screenshot(omit_background=True)

        def do_tamanho(lado: int) -> bytes:
            return png(lado, icone(escala=0.78) if lado <= 32 else icone())  # pequeno: símbolo maior, para ler bem

        for nome, lado in PNGS.items():
            (MARCA / nome).write_bytes(do_tamanho(lado))
        # o iOS arredonda sozinho: o quadrado vai cheio
        (MARCA / "apple-touch-icon.png").write_bytes(png(180, icone(raio=0)))
        quadros = [Image.open(io.BytesIO(do_tamanho(lado))) for lado in ICO]
        quadros[-1].save(MARCA / "favicon.ico", sizes=[(n, n) for n in ICO], append_images=quadros[:-1])
        navegador.close()
    print(f"Ícones em {MARCA}")


if __name__ == "__main__":
    main()
