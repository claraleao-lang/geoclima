"""Recorta os ZIPs oficiais do IBGE para os municípios do atlas."""

import argparse
import gzip
from pathlib import Path

import geopandas as gpd

from geoclima import DATA

MUNICIPIOS = {"SP": "3549904", "MG": "3120508"}
BAIRROS_IBGE = "https://geoftp.ibge.gov.br/organizacao_do_territorio/malhas_territoriais/malhas_de_setores_censitarios__divisoes_intramunicipais/censo_2022/bairros/shp/UF/"
RUAS_IBGE = "https://www.ibge.gov.br/geociencias/organizacao-do-territorio/malhas-territoriais/28971-bases-de-faces-de-logradouros-do-brasil.html"


def recortar(zip_path, code, kind):
    source = "zip://" + zip_path.resolve().as_posix()
    if kind == "ruas":
        uf = zip_path.name[:2]
        source += f"!{uf}/{code}_faces_de_logradouros_2022.shp"
        frame = gpd.read_file(source, columns=[]).to_crs(4326)
    else:
        frame = gpd.read_file(source, columns=["NM_BAIRRO"],
                              where=f"CD_MUN = '{code}'").to_crs(4326)
    frame = frame.loc[frame.geometry.notna() & ~frame.geometry.is_empty].copy()
    frame.geometry = frame.geometry.simplify(.000015, preserve_topology=True)
    DATA.mkdir(exist_ok=True)
    target = DATA / f"{code}-{kind}.geojson.gz"
    target.write_bytes(gzip.compress(frame.to_json(drop_id=True, separators=(",", ":")).encode(), mtime=0))
    print(f"{code} {kind}: {len(frame):,} feições")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pasta", type=Path, help="Pasta com SP-bairros.zip, MG-bairros.zip, SP-ruas.zip e MG-ruas.zip.")
    parser.add_argument("--camada", choices=["bairros", "ruas"], nargs="+", default=["bairros", "ruas"])
    args = parser.parse_args()
    for kind in args.camada:
        for uf, code in MUNICIPIOS.items():
            recortar(args.pasta / f"{uf}-{kind}.zip", code, kind)
