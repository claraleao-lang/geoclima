"""Carrega ruas locais e consulta a cartografia oficial de inundação do SGB."""

import argparse
import gzip
import json
from pathlib import Path
from unicodedata import normalize
from urllib.parse import urlencode
from urllib.request import urlopen
from zipfile import ZipFile

import geopandas as gpd

from dados_atlas import CLASSES, SGB_LAYER
from geoclima import DATA


def ruas(code):
    archive = DATA / "ruas_sp_2022.zip"
    if not archive.exists():
        return None
    with ZipFile(archive) as source:
        try:
            return json.loads(source.read(f"{code}.json"))
        except KeyError:
            return None


def inundacao(nome):
    upper = nome.upper()
    plain = "".join(letter for letter in normalize("NFKD", upper) if letter.isascii())
    quoted = ", ".join("'" + value.replace("'", "''") + "'" for value in sorted({upper, plain}))
    query = urlencode({
        "where": f"uf='SP' AND municipio IN ({quoted})",
        "outFields": "classe,municipio,ano,executor", "f": "geojson", "outSR": 4326,
        "geometryPrecision": 5, "maxAllowableOffset": .00008,
    })
    with urlopen(f"{SGB_LAYER}/query?{query}", timeout=12) as response:
        result = json.load(response)
    if "error" in result or result.get("exceededTransferLimit") or "features" not in result:
        raise ValueError("O SGB não devolveu uma camada completa.")
    result["features"] = [feature for feature in result["features"]
                          if feature.get("geometry") and feature["properties"]["classe"] in CLASSES]
    return result


def preparar_bairros(arquivo):
    frame = gpd.read_file(f"zip://{arquivo.resolve().as_posix()}",
                          columns=["CD_MUN", "NM_BAIRRO"]).to_crs(4326)
    frame = frame.loc[frame.geometry.notna() & ~frame.geometry.is_empty].copy()
    frame.geometry = frame.geometry.simplify(.00005, preserve_topology=True)
    cities = {str(code): json.loads(group[["NM_BAIRRO", "geometry"]].to_json(drop_id=True))
              for code, group in frame.groupby("CD_MUN")}
    target = DATA / "bairros_sp.json.gz"
    target.write_bytes(gzip.compress(json.dumps(cities, ensure_ascii=False,
                                                separators=(",", ":")).encode("utf-8"), mtime=0))
    print(f"{len(cities)} municípios com bairros na malha do IBGE.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bairros", type=Path)
    preparar_bairros(parser.parse_args().bairros)
