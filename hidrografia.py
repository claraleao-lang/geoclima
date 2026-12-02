"""Consulta a ANA e recorta a hidrografia pelos limites municipais do IBGE."""

import gzip
import json
from urllib.parse import urlencode
from urllib.request import urlopen

from shapely.geometry import mapping, shape
from shapely.ops import unary_union

from geoclima import DATA

ANA = "https://portal1.snirh.gov.br/server/rest/services/Hosted/main_geoft_bho6_trecho_drenagem/FeatureServer/0"
ANA_METADATA = "https://metadados.snirh.gov.br/geonetwork/srv/por/catalog.search#/metadata/32e309da-a8c1-443f-90ac-0cd79ce6a33d"
HYDRO_COLOR = "#087e9b"


def query(**parameters):
    with urlopen(f"{ANA}/query?{urlencode(parameters)}", timeout=45) as response:
        result = json.load(response)
    if "error" in result or result.get("exceededTransferLimit"):
        raise ValueError(f"Resposta incompleta da ANA: {result.get('error', 'limite de transferência')}")
    return result


def line_parts(geometry):
    if geometry.geom_type == "LineString":
        if not geometry.is_empty:
            yield geometry
    elif geometry.geom_type in {"MultiLineString", "GeometryCollection"}:
        for part in geometry.geoms:
            yield from line_parts(part)


def prepare(code, boundary_filename):
    boundary = json.loads((DATA / boundary_filename).read_text(encoding="utf-8"))
    polygon = unary_union([shape(feature["geometry"]) for feature in boundary["features"]])
    envelope = ",".join(map(str, polygon.bounds))
    ids = query(geometry=envelope, geometryType="esriGeometryEnvelope",
                spatialRel="esriSpatialRelIntersects", inSR=4326, returnIdsOnly="true", f="json")
    ids = sorted(set(ids["objectIds"] or []))
    features = []
    versions = set()
    for offset in range(0, len(ids), 250):
        batch = ids[offset:offset + 250]
        result = query(objectIds=",".join(map(str, batch)), outFields="noriocomp,nooriginal,dsversao",
                       outSR=4326, geometryPrecision=6, f="geojson")
        if len(result["features"]) != len(batch):
            raise ValueError(f"A ANA não devolveu todos os trechos solicitados para {code}.")
        for feature in result["features"]:
            if not feature["geometry"]:
                continue
            lines = line_parts(shape(feature["geometry"]).intersection(polygon))
            props = {key.upper(): value for key, value in feature["properties"].items()}
            name = (props.get("NOORIGINAL") or props.get("NORIOCOMP") or "").strip()
            if props.get("DSVERSAO"):
                versions.add(props["DSVERSAO"])
            features.extend({"type": "Feature", "geometry": mapping(line),
                             "properties": {"nome": name}} for line in lines)
    if not features:
        raise ValueError(f"A consulta não retornou trechos de drenagem para {code}.")
    target = DATA / f"{code}-rios.geojson.gz"
    content = {"type": "FeatureCollection", "features": features, "fonte": ANA,
               "versoes": sorted(versions)}
    temporary = target.with_suffix(".tmp")
    temporary.write_bytes(gzip.compress(json.dumps(content, ensure_ascii=False,
                                                   separators=(",", ":")).encode("utf-8"), mtime=0))
    temporary.replace(target)
    print(f"{code}: {len(features)} trechos da ANA recortados. Versões: {sorted(versions)}.")


if __name__ == "__main__":
    prepare("3549904", "limite_ibge.geojson")
    prepare("3120508", "limite_cristina.geojson")
