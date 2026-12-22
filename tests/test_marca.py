"""Marca (app/static/brand), fontes e cores: um desenho só para tudo, licenças junto e contraste AA nos dois temas."""
from __future__ import annotations

import json
import re
import struct
from pathlib import Path

import pytest

from app.services import embutir

RAIZ = Path(__file__).resolve().parents[1]
ESTATICO = RAIZ / "app" / "static"
MARCA = ESTATICO / "brand"
CSS = (ESTATICO / "style.css").read_text(encoding="utf-8")


def _tokens(seletor: str) -> dict[str, str]:
    bloco = CSS.split(f"\n{seletor} {{", 1)[1].split("\n}", 1)[0]
    return dict(re.findall(r"--([\w-]+):\s*(#[0-9a-f]{6})\b", bloco))


ESCURO = _tokens(":root")
CLARO = ESCURO | _tokens('html[data-theme="light"]')


def _luz(cor: str) -> float:
    canais = [int(cor[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in canais)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contraste(a: str, b: str) -> float:
    claro, escuro = sorted((_luz(a), _luz(b)), reverse=True)
    return (claro + 0.05) / (escuro + 0.05)


@pytest.mark.parametrize("tema", [CLARO, ESCURO], ids=["claro", "escuro"])
def test_textos_passam_no_contraste_aa(tema):
    for texto in ("text", "text-2", "muted", "brand-text", "up", "down", "warn"):
        for fundo in ("page", "surface", "surface-2"):
            assert _contraste(tema[texto], tema[fundo]) >= 4.5, (texto, fundo)
    assert _contraste(tema["on-brand"], tema["brand"]) >= 4.5


def test_icone_usa_o_mesmo_desenho_do_simbolo():
    desenhos = [re.search(r' d="([^"]+)"', (MARCA / nome).read_text(encoding="utf-8"))[1] for nome in ("simbolo.svg", "icone.svg")]
    assert desenhos[0] == desenhos[1]


@pytest.mark.parametrize(("nome", "lado"), [
    ("favicon-16.png", 16), ("favicon-32.png", 32), ("apple-touch-icon.png", 180), ("icon-192.png", 192), ("icon-512.png", 512),
])
def test_icones_tem_o_tamanho_do_nome(nome, lado):
    dados = (MARCA / nome).read_bytes()
    assert struct.unpack(">II", dados[16:24]) == (lado, lado)


def test_favicon_ico_tem_os_tamanhos_do_windows():
    dados = (MARCA / "favicon.ico").read_bytes()
    lados = {dados[6 + 16 * i] or 256 for i in range(struct.unpack("<H", dados[4:6])[0])}
    assert {16, 32, 48, 256} <= lados


def test_arquivos_citados_no_css_e_no_manifesto_existem():
    citados = re.findall(r'url\("/static/([^"]+)"\)', CSS)
    assert citados and all((ESTATICO / c).is_file() for c in citados)
    manifesto = json.loads((MARCA / "site.webmanifest").read_text(encoding="utf-8"))
    assert all((ESTATICO / i["src"].removeprefix("/static/")).is_file() for i in manifesto["icons"])


def test_fontes_vao_com_a_licenca_e_embutidas_no_relatorio():
    for nome in ("Inter", "Bricolage"):
        assert "SIL OPEN FONT LICENSE" in (ESTATICO / "fonts" / f"LICENSE-{nome}.txt").read_text(encoding="utf-8").upper()
    faces = embutir.font_faces()
    assert '"Inter"' in faces and '"Bricolage Grotesque"' in faces and "url(/" not in faces


def test_marca_aparece_no_menu(client):
    pagina = client.get("/").text
    assert "/static/brand/simbolo.svg#simbolo" in pagina and "mascote" not in pagina
