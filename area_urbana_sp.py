"""Calcula o enquadramento da maior área urbanizada do IBGE em cada município."""

import argparse
import gzip
import json
from math import log2
from pathlib import Path
from zipfile import ZipFile

import geopandas as gpd
from shapely.geometry import shape

from geoclima import DATA

AREAS_URBANAS = "https://www.ibge.gov.br/geociencias/todos-os-produtos-geociencias/15789-areas-urbanizadas.html"


def preparar(arquivo):
    municipalities = json.loads(gzip.decompress((DATA / "municipios_sp_2025.json.gz").read_bytes()))
    borders = gpd.GeoDataFrame({
        "code": [city["code"] for city in municipalities.values()],
        "geometry": [shape(city["limite"]["features"][0]["geometry"]) for city in municipalities.values()],
    }, crs=4326)
    with ZipFile(arquivo) as archive:
        member = next(name for name in archive.namelist() if name.endswith(".shp"))
    urban = gpd.read_file(f"zip://{arquivo.resolve().as_posix()}!{member}", columns=["Tipo"],
                          where="Tipo = 'Área urbanizada'").to_crs(4326)
    clipped = gpd.overlay(urban[["geometry"]], borders, how="intersection", keep_geom_type=True)
    clipped["area"] = clipped.to_crs(5880).area
    largest = clipped.loc[clipped["area"].gt(0)].sort_values("area").drop_duplicates("code", keep="last")
    centers = {}
    for row in largest.itertuples(index=False):
        west, south, east, north = row.geometry.bounds
        span = max(east - west, (north - south) * 1.1, .013)
        centers[row.code] = [(north + south) / 2, (west + east) / 2, min(13, log2(105 / span))]
    (DATA / "sedes_sp.json").write_text(json.dumps(centers, separators=(",", ":")), encoding="utf-8")
    print(f"{len(centers)} enquadramentos urbanos encontrados.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arquivo", type=Path)
    preparar(parser.parse_args().arquivo)
