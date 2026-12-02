"""Carrega ruas locais e consulta a cartografia oficial de inundação do SGB."""

import argparse
import gzip
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unicodedata import normalize
from urllib.parse import urlencode
from urllib.request import urlopen
from zipfile import ZIP_DEFLATED, ZipFile

import geopandas as gpd

from dados_atlas import CLASSES, SGB_LAYER
from geoclima import DATA

SGB_ARCHIVE = DATA / "inundacao_sp_sgb.zip"
SGB_CATALOG = "https://www.sgb.gov.br/sao-paulo-cartografia-de-suscetibilidade"
# O IBGE usa Luiz com Z e o cadastro da camada do SGB usa Luis com S.
SGB_NAMES = {"SAO LUIZ DO PARAITINGA": "SAO LUIS DO PARAITINGA"}


def ruas(code):
    archive = DATA / "ruas_sp_2022.zip"
    if not archive.exists():
        return None
    with ZipFile(archive) as source:
        try:
            return json.loads(source.read(f"{code}.json"))
        except KeyError:
            return None


def chave_municipio(nome):
    return "".join(letter for letter in normalize("NFKD", nome.strip().upper()) if letter.isascii())


def consultar_sgb(**params):
    with urlopen(f"{SGB_LAYER}/query?{urlencode(params)}", timeout=45) as response:
        result = json.load(response)
    if "error" in result or "features" not in result:
        raise ValueError(f"Resposta inválida do SGB: {result.get('error', 'sem feições')}")
    return result


def baixar_inundacao(nome):
    quoted = nome.replace("'", "''")
    features = []
    offset = 0
    while True:
        result = consultar_sgb(
            where=f"uf='SP' AND municipio='{quoted}'", outFields="classe,municipio,ano,executor",
            f="geojson", outSR=4326, geometryPrecision=5, maxAllowableOffset=.00008,
            orderByFields="objectid", resultOffset=offset, resultRecordCount=1000,
        )
        page = result["features"]
        features.extend(feature for feature in page
                        if feature.get("geometry") and feature["properties"]["classe"] in CLASSES)
        if len(page) < 1000 and not result.get("exceededTransferLimit"):
            return chave_municipio(nome), features
        if not page:
            raise ValueError(f"Paginação incompleta no SGB para {nome}")
        offset += len(page)


def inundacao(nome):
    key = chave_municipio(nome)
    with ZipFile(SGB_ARCHIVE) as source:
        try:
            return json.loads(source.read(f"{SGB_NAMES.get(key, key)}.json"))
        except KeyError:
            return None


def preparar_inundacao():
    catalog = consultar_sgb(where="uf='SP'", outFields="municipio", returnDistinctValues="true",
                            returnGeometry="false", f="json")
    if catalog.get("exceededTransferLimit"):
        raise ValueError("Cadastro de municípios incompleto no SGB")
    names = sorted({row["attributes"]["municipio"] for row in catalog["features"]
                    if row["attributes"]["municipio"]})
    cities = {}
    with ThreadPoolExecutor(max_workers=6) as executor:
        for key, features in executor.map(baixar_inundacao, names):
            if features:
                cities.setdefault(key, []).extend(features)
    if not cities:
        raise ValueError("Nenhuma carta de inundação retornada pelo SGB")
    temporary = SGB_ARCHIVE.with_suffix(".tmp")
    with ZipFile(temporary, "w", compression=ZIP_DEFLATED) as output:
        for key, features in sorted(cities.items()):
            output.writestr(f"{key}.json", json.dumps({"type": "FeatureCollection", "features": features},
                                                     ensure_ascii=False, separators=(",", ":")))
    temporary.replace(SGB_ARCHIVE)
    print(f"{len(cities)} municípios com polígonos de inundação do SGB.")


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
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("bairros", type=Path, nargs="?")
    inputs.add_argument("--inundacao", action="store_true")
    args = parser.parse_args()
    if args.inundacao:
        preparar_inundacao()
    else:
        preparar_bairros(args.bairros)
