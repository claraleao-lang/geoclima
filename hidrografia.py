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


def query(timeout=45, **parameters):
    with urlopen(f"{ANA}/query?{urlencode(parameters)}", timeout=timeout) as response:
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
    content = extract(boundary)
    if not content["features"]:
        raise ValueError(f"A consulta não retornou trechos de drenagem para {code}.")
    target = DATA / f"{code}-rios.geojson.gz"
    temporary = target.with_suffix(".tmp")
    temporary.write_bytes(gzip.compress(json.dumps(content, ensure_ascii=False,
                                                   separators=(",", ":")).encode("utf-8"), mtime=0))
    temporary.replace(target)
    print(f"{code}: {len(content['features'])} trechos da ANA recortados. Versões: {content['versoes']}.")


def extract(boundary, *, statewide=False):
    polygon = unary_union([shape(feature["geometry"]) for feature in boundary["features"]])
    envelope = ",".join(map(str, polygon.bounds))
    where = "(nooriginal IS NOT NULL AND nooriginal <> '') OR nuareamont >= 5" if statewide else "1=1"
    timeout = 12 if statewide else 45
    ids = query(geometry=envelope, geometryType="esriGeometryEnvelope",
                spatialRel="esriSpatialRelIntersects", inSR=4326, returnIdsOnly="true", f="json",
                where=where, timeout=timeout)
    ids = sorted(set(ids["objectIds"] or []))
    features = []
    versions = set()
    batch_size = 750 if statewide else 250
    for offset in range(0, len(ids), batch_size):
        batch = ids[offset:offset + batch_size]
        result = query(objectIds=",".join(map(str, batch)), outFields="noriocomp,nooriginal,dsversao,nuareamont",
                       outSR=4326, geometryPrecision=6, f="geojson", timeout=timeout)
        if len(result["features"]) != len(batch):
            raise ValueError("A ANA não devolveu todos os trechos solicitados.")
        for feature in result["features"]:
            if not feature["geometry"]:
                continue
            lines = line_parts(shape(feature["geometry"]).intersection(polygon))
            props = {key.upper(): value for key, value in feature["properties"].items()}
            name = (props.get("NOORIGINAL") or props.get("NORIOCOMP") or "").strip()
            if props.get("DSVERSAO"):
                versions.add(props["DSVERSAO"])
            features.extend({"type": "Feature", "geometry": mapping(line),
                             "properties": {"nome": name, "area_montante": props.get("NUAREAMONT")}}
                            for line in lines)
    return {"type": "FeatureCollection", "features": features, "fonte": ANA,
            "versoes": sorted(versions)}


if __name__ == "__main__":
    prepare("3549904", "limite_ibge.geojson")
    prepare("3120508", "limite_cristina.geojson")
