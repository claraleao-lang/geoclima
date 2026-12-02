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
CANAS_CARTA = "https://rigeo.sgb.gov.br/handle/doc/21265"
CANAS_LAYER = DATA / "canas-inundacao-sgb.geojson.gz"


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
    if key == "CANAS" and CANAS_LAYER.exists():
        return json.loads(gzip.decompress(CANAS_LAYER.read_bytes()))
    with ZipFile(SGB_ARCHIVE) as source:
        try:
            return json.loads(source.read(f"{SGB_NAMES.get(key, key)}.json"))
        except KeyError:
            return None


def preparar_carta_canas(arquivo):
    layer = "12.Suscetibilidade/SuscetibilidadeInundacao.shp"
    frame = gpd.read_file(f"zip://{arquivo.resolve().as_posix()}!{layer}")
    if set(frame["Municipio"].str.strip().str.upper()) != {"CANAS"} or set(frame["UF"]) != {"SP"}:
        raise ValueError("O arquivo precisa conter a carta de Canas/SP.")
    frame["classe"] = frame["Classe"].str.strip().replace({"Media": "Média"})
    if set(frame["classe"]) != set(CLASSES) or frame.geometry.is_empty.any() or not frame.geometry.is_valid.all():
        raise ValueError("Classes ou geometrias inesperadas na carta de Canas.")
    frame["ano"] = 2018
    result = json.loads(frame[["classe", "ano", "geometry"]].to_crs(4326).to_json(drop_id=True))
    result.update(fonte=CANAS_CARTA, escala="1:25.000")
    CANAS_LAYER.write_bytes(gzip.compress(json.dumps(result, ensure_ascii=False,
                                                     separators=(",", ":")).encode("utf-8"), mtime=0))
    print(f"{len(frame)} polígonos de inundação da carta oficial de Canas.")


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
    inputs.add_argument("--carta-canas", type=Path)
    args = parser.parse_args()
    if args.inundacao:
        preparar_inundacao()
    elif args.carta_canas:
        preparar_carta_canas(args.carta_canas)
    else:
        preparar_bairros(args.bairros)
