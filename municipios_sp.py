"""Prepara os limites e as áreas da malha municipal do IBGE para o atlas."""

import argparse
import gzip
import json
from math import log2
from pathlib import Path

import geopandas as gpd
from shapely.geometry import mapping

from geoclima import DATA

MALHA_SP = "https://geoftp.ibge.gov.br/organizacao_do_territorio/malhas_territoriais/malhas_municipais/municipio_2025/UFs/SP/"


def preparar(arquivo):
    frame = gpd.read_file(f"zip://{arquivo.resolve().as_posix()}").to_crs(4326)
    if len(frame) != 645 or frame["CD_MUN"].nunique() != 645 or not frame["CD_MUN"].str.startswith("35").all():
        raise ValueError("A malha precisa ter os 645 municípios paulistas.")
    cidades = {}
    for row in frame.itertuples(index=False):
        geometry = row.geometry.simplify(.0002, preserve_topology=True)
        west, south, east, north = geometry.bounds
        span = max(east - west, (north - south) * 1.1)
        center = [(north + south) / 2, (west + east) / 2, min(13, log2(100 / span))]
        area = f"{row.AREA_KM2:,.3f}".translate(str.maketrans(",.", ".,"))
        boundary = {"type": "FeatureCollection", "features": [
            {"type": "Feature", "properties": {"codarea": row.CD_MUN}, "geometry": mapping(geometry)}
        ]}
        cidades[f"{row.NM_MUN} · SP"] = {
            "code": row.CD_MUN, "area": area, "center": center, "limite": boundary,
        }
    target = DATA / "municipios_sp_2025.json.gz"
    temporary = target.with_suffix(".tmp")
    content = json.dumps(cidades, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    temporary.write_bytes(gzip.compress(content, mtime=0))
    temporary.replace(target)
    print(f"{len(cidades)} municípios carregados.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arquivo", type=Path)
    preparar(parser.parse_args().arquivo)
