"""Gera as capturas do README (docs/imagens) com os dados fictícios da demonstração.

    python packaging/capturas.py [nome ...]

Sobe o app como nos testes de navegador (tests/e2e/servidor.py): pasta temporária, cofre falso e sem rede, então
nada da base do usuário aparece. Sem argumentos, refaz todas; com nomes (ex.: inicio bens), só essas. Precisa de
requirements-e2e.txt e `python -m playwright install chromium`. Rode de novo quando uma tela mudar de cara.
"""
from __future__ import annotations

import os
import re
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from collections.abc import Callable
from pathlib import Path

from playwright.sync_api import Route, sync_playwright

ROOT = Path(__file__).resolve().parent.parent
SAIDA = ROOT / "docs" / "imagens"
# A demonstração é montada em volta de "hoje". No começo do mês os gráficos saem quase vazios, e com a data fixa as
# capturas não mudam de números a cada vez que são refeitas.
DIA = "2026-12-08 15:00:00"
COMPUTADOR = {"width": 1360, "height": 850}

# nome do arquivo: (endereço, tema, tamanho da janela)
CAPTURAS = {
    "inicio": ("/", "claro", COMPUTADOR),
    "inicio-escuro": ("/", "escuro", COMPUTADOR),
    "proximos-dias": ("/contas/proximos", "claro", COMPUTADOR),
    "gastos": ("/contas", "claro", COMPUTADOR),
    "investimentos": ("/investimentos", "claro", COMPUTADOR),
    "bens": ("/patrimonio", "claro", COMPUTADOR),
    "imposto-de-renda": ("/imposto-de-renda", "claro", COMPUTADOR),
    "revisar": ("/revisar", "claro", COMPUTADOR),
}


def _servidor(pasta: str) -> None:
    """Roda em outro processo: o app da demonstração com a data parada em DIA."""
    import pydantic.v1  # noqa: F401  (o pydantic não carrega com a data já trocada)
    from freezegun import freeze_time

    sys.path.insert(0, str(ROOT))
    with freeze_time(DIA, tick=True):
        from tests.e2e import servidor

        sys.argv = [servidor.__file__, pasta]
        servidor.main()


def _porta_livre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _esperar(url: str, servidor: subprocess.Popen) -> None:
    for _ in range(120):
        if servidor.poll() is not None:
            raise SystemExit("O servidor de demonstração não subiu.")
        try:
            urllib.request.urlopen(url, timeout=2)
            return
        except OSError:
            time.sleep(0.5)
    raise SystemExit("O servidor de demonstração demorou demais.")


def _com_tema(tema: str) -> Callable[[Route], None]:
    """Troca o tema só na página entregue ao navegador; a preferência salva no app não muda."""
    def entregar(rota: Route) -> None:
        resposta = rota.fetch()
        html = re.sub(r'data-tema-padrao="\w+"', f'data-tema-padrao="{tema}"', resposta.text(), count=1)
        rota.fulfill(response=resposta, body=html)
    return entregar


def main(nomes: list[str]) -> None:
    desconhecidas = set(nomes) - set(CAPTURAS)
    if desconhecidas:
        raise SystemExit(f"Captura desconhecida: {', '.join(sorted(desconhecidas))}. Use: {', '.join(CAPTURAS)}")
    SAIDA.mkdir(parents=True, exist_ok=True)
    porta = _porta_livre()
    url = f"http://127.0.0.1:{porta}"
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as pasta:
        servidor = subprocess.Popen([sys.executable, __file__, "--servidor", pasta],
                                    env={**os.environ, "TABIMONEY_PORTA": str(porta)})
        try:
            _esperar(url, servidor)
            with sync_playwright() as p:
                navegador = p.chromium.launch()
                for nome in nomes or CAPTURAS:
                    caminho, tema, janela = CAPTURAS[nome]
                    pagina = navegador.new_page(viewport=janela, device_scale_factor=2, locale="pt-BR",
                                                reduced_motion="reduce")
                    pagina.route(url + caminho, _com_tema(tema))
                    pagina.goto(url + caminho, wait_until="networkidle")
                    pagina.evaluate("document.fonts.ready")
                    pagina.screenshot(path=SAIDA / f"{nome}.png")
                    pagina.close()
                    print(f"docs/imagens/{nome}.png")
                navegador.close()
        finally:
            servidor.terminate()
            servidor.wait(timeout=10)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--servidor"]:
        _servidor(sys.argv[2])
    else:
        main(sys.argv[1:])
