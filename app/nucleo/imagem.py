"""SVG para PNG, sem navegador e sem programa instalado: biblioteca resvg, com a fonte Liberation Sans que vem na pasta
fontes/ (licença SIL OFL 1.1, ao lado). As fontes do computador ficam desligadas, para a imagem sair igual em qualquer
máquina."""
from pathlib import Path

from .calculo import Parou

FONTES = [Path(__file__).resolve().parent.parent / "fontes" / f"LiberationSans-{peso}.ttf" for peso in ("Regular", "Bold")]
ZOOM = 2.5                       # 1000 px de desenho viram 2500 px de imagem


def png(svg: str) -> bytes:
    faltam = [f.name for f in FONTES if not f.is_file()]
    if faltam:
        raise Parou(f"faltam arquivos de fonte na pasta do programa: {', '.join(faltam)}")
    import resvg_py
    return bytes(resvg_py.svg_to_bytes(svg_string=svg, zoom=ZOOM, background="#ffffff", skip_system_fonts=True,
                                       font_files=[str(f) for f in FONTES], sans_serif_family="Liberation Sans"))
