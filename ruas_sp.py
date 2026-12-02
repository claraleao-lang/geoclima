"""Empacota as faces de logradouros do Censo 2022 por município."""

import argparse
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import geopandas as gpd
from shapely import set_precision

from geoclima import DATA
from hidrografia import line_parts


def preparar(arquivo):
    target = DATA / "ruas_sp_2022.zip"
    temporary = target.with_suffix(".tmp")
    with ZipFile(arquivo) as source:
        municipalities = [name for name in source.namelist() if name.endswith(".shp")]
    if len(municipalities) != 645:
        raise ValueError(f"Esperava 645 arquivos municipais, encontrei {len(municipalities)}.")
    with ZipFile(temporary, "w", compression=ZIP_DEFLATED, compresslevel=5) as output:
        for member in municipalities:
            code = Path(member).name.split("_")[0]
            frame = gpd.read_file(f"zip://{arquivo.resolve().as_posix()}!{member}", columns=[]).to_crs(4326)
            valid = frame.geometry.dropna().simplify(.00002, preserve_topology=True)
            coordinates = [
                [[round(x, 5), round(y, 5)] for x, y in part.coords]
                for geom in set_precision(valid.array, .00001) for part in line_parts(geom)
            ]
            feature = {"type": "Feature", "properties": {},
                       "geometry": {"type": "MultiLineString", "coordinates": coordinates}}
            collection = {"type": "FeatureCollection", "features": [feature] if coordinates else []}
            output.writestr(f"{code}.json", json.dumps(collection, separators=(",", ":")))
    temporary.replace(target)
    print(f"{len(municipalities)} municípios, {target.stat().st_size:,} bytes.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arquivo", type=Path)
    preparar(parser.parse_args().arquivo)
