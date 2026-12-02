"""Guarda um recorte fixo das consultas públicas do Cemaden e do SGB."""

import argparse
from datetime import datetime
import json
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

DATA = Path(__file__).resolve().parent / "data"
CEMADEN_JSON = "https://resources.cemaden.gov.br/graficos/interativo/getJson2.php?uf=SP"
SGB_LAYER = "https://geoportal.sgb.gov.br/server/rest/services/gestaoterritorial/inundacao/FeatureServer/0"
SGB_QUERY = SGB_LAYER + "/query?" + urlencode({
    "where": "uf='SP' AND municipio IN ('SÃO JOSÉ DOS CAMPOS','SAO JOSE DOS CAMPOS')",
    "outFields": "classe,municipio,ano,executor",
    "f": "geojson", "outSR": 4326, "geometryPrecision": 5, "maxAllowableOffset": 0.00008,
})
HOURS = (6, 12, 24, 48, 72, 96)
CLASSES = {"Baixa": "#c1dafa", "Média": "#689be3", "Alta": "#284ba1"}


def read(path, url):
    if path:
        return json.loads(path.read_bytes())
    with urlopen(url, timeout=45) as response:
        return json.load(response)


def prepare(cemaden_path, sgb_path):
    stations = read(cemaden_path, CEMADEN_JSON)
    observations = []
    for row in stations:
        if (str(row["codibge"]) != "3549904" or row["tipoestacao"] != 1
                or row["nomeestacao"].strip().casefold().startswith("teste")
                or not row.get("datahoraUltimovalor")):
            continue
        stamp = datetime.strptime(row["datahoraUltimovalor"], "%d/%m/%y %H:%M")
        values = {str(h): row.get(f"acc{h}hr") for h in HOURS}
        observations.append({
            "id": row["idestacao"], "nome": row["nomeestacao"],
            "fim_utc": stamp.isoformat(timespec="minutes"),
            "mm": {h: v if isinstance(v, (int, float)) and v >= 0 else None
                   for h, v in values.items()},
        })
    if not observations:
        raise ValueError("A consulta do Cemaden não retornou leituras locais.")
    date = max(row["fim_utc"] for row in observations)[:10]
    observations = [row for row in observations if row["fim_utc"].startswith(date)]
    if not any(row["mm"]["24"] is not None for row in observations):
        raise ValueError("O recorte mais recente não possui acumulados de 24 horas.")
    flood = read(sgb_path, SGB_QUERY)
    if flood.get("exceededTransferLimit") or not flood.get("features"):
        raise ValueError("A consulta do SGB retornou geometria ausente ou incompleta.")
    for feature in flood["features"]:
        if (feature["properties"]["classe"] not in CLASSES
                or feature["properties"]["municipio"] not in {"SÃO JOSÉ DOS CAMPOS", "SAO JOSE DOS CAMPOS"}):
            raise ValueError("Feição fora do recorte municipal ou classe não reconhecida.")
    atlas = {"cemaden": {"fonte": CEMADEN_JSON, "data_utc": date, "leituras": observations},
             "sgb": {"fonte": SGB_QUERY, "geometria": flood}}
    DATA.mkdir(exist_ok=True)
    temporary = DATA / "atlas_oficial.json.tmp"
    temporary.write_text(json.dumps(atlas, ensure_ascii=False, separators=(",", ":"), allow_nan=False),
                         encoding="utf-8")
    temporary.replace(DATA / "atlas_oficial.json")
    print(f"{len(observations)} estações com registro em {date} e {len(flood['features'])} feições do SGB.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cemaden", type=Path, help="Resposta JSON original do Cemaden.")
    parser.add_argument("--sgb", type=Path, help="Resposta GeoJSON original do SGB.")
    args = parser.parse_args()
    prepare(args.cemaden, args.sgb)
