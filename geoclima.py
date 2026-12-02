"""Preparação de dados oficiais e agregação pluviométrica em UTC."""

import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
from urllib.request import urlopen
from zipfile import ZipFile

import geopandas as gpd
import pandas as pd
from shapely.geometry import Point

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
IBGE = "https://www.ibge.gov.br/cidades-e-estados/sp/sao-jose-dos-campos.html"
MALHA = ("https://servicodados.ibge.gov.br/api/v3/malhas/municipios/3549904"
         "?formato=application%2Fvnd.geo%2Bjson&qualidade=intermediaria")
INMET = "https://portal.inmet.gov.br/dadoshistoricos/"
CEMADEN = "https://www2.cemaden.gov.br/mapainterativo/"
SGB = "https://rigeo.sgb.gov.br/handle/doc/15214"


def download(url):
    with urlopen(url, timeout=90) as response:
        return response.read()


def read_inmet(blob, year, code):
    with ZipFile(BytesIO(blob)) as archive:
        matches = [name for name in archive.namelist()
                   if name.lower().endswith(".csv") and f"_{code}_" in name.upper()]
        if len(matches) != 1:
            raise ValueError(f"{year}: era esperado um CSV para {code}, encontrados {len(matches)}.")
        member = matches[0]
        raw = archive.read(member)
    lines = raw.decode("latin-1").splitlines()
    metadata = {}
    for line in lines[:8]:
        key, _, value = line.partition(";")
        metadata[key.strip().rstrip(":")] = value.strip()
    if metadata["CODIGO (WMO)"] != code:
        raise ValueError(f"Código da estação não confere em {member}.")
    frame = pd.read_csv(BytesIO(raw), encoding="latin-1", sep=";", skiprows=8, dtype=str,
                        index_col=False)
    day, hour = frame.columns[:2]
    rain = next(name for name in frame if name.upper().startswith("PRECIPITA"))
    clock = frame[hour].str.extract(r"^\s*([0-2][0-9]):?00\s*(?:UTC)?\s*$")[0]
    date_text = frame[day].str.strip().str.replace("/", "-", regex=False)
    timestamp = pd.to_datetime(date_text + " " + clock + ":00", format="%Y-%m-%d %H:%M",
                               errors="raise", utc=True)
    if timestamp.isna().any() or not timestamp.dt.year.eq(year).all():
        raise ValueError(f"Datas inválidas ou fora do ano em {member}.")
    values = pd.to_numeric(frame[rain].str.replace(",", ".", regex=False), errors="coerce")
    values = values.where(values.ge(0) & values.lt(float("inf")))
    series = pd.Series(values.to_numpy(), index=timestamp, name="chuva_mm")
    conflicts = series.groupby(level=0).nunique().gt(1)
    series = series.groupby(level=0).first()
    series.loc[conflicts[conflicts].index] = float("nan")
    station = {
        "codigo": code,
        "nome": metadata["ESTACAO"],
        "uf": metadata["UF"],
        "latitude": float(metadata["LATITUDE"].replace(",", ".")),
        "longitude": float(metadata["LONGITUDE"].replace(",", ".")),
    }
    return station, series, member


def summarize(series, start, end):
    """Cada dia selecionado tem 24 horários esperados, inclusive nas lacunas."""
    dates = pd.date_range(start, end, freq="D", tz="UTC")
    hours = pd.date_range(dates[0], dates[-1] + pd.Timedelta(hours=23), freq="h")
    window = series.reindex(hours)
    daily = pd.DataFrame({
        "horas_validas": window.resample("D").count(),
        "chuva_mm": window.resample("D").sum(min_count=24),
    })
    months = daily.resample("MS")
    monthly = pd.DataFrame({
        "dias_esperados": months.size(),
        "dias_completos": months["chuva_mm"].count(),
        "chuva_mm": months["chuva_mm"].sum(min_count=1),
    })
    monthly["chuva_mm"] = monthly["chuva_mm"].where(
        monthly["dias_completos"].eq(monthly["dias_esperados"])
        & monthly["dias_esperados"].eq(monthly.index.days_in_month)
    )
    return daily, monthly


def build(args):
    local_boundary = args.malha or DATA / "limite_ibge.geojson"
    boundary_blob = (local_boundary.read_bytes() if args.malha or local_boundary.exists()
                     else download(MALHA))
    boundary = gpd.read_file(BytesIO(boundary_blob)).to_crs(4326)
    if (boundary.empty or not boundary.geom_type.isin(["Polygon", "MultiPolygon"]).all()
            or not boundary.is_valid.all() or "codarea" not in boundary
            or not boundary["codarea"].astype(str).eq("3549904").all()):
        raise ValueError("A malha precisa conter polígonos válidos do município IBGE 3549904.")
    all_series, sources = [], []
    station = None
    for year in sorted(set(args.anos)):
        url = f"https://portal.inmet.gov.br/uploads/dadoshistoricos/{year}.zip"
        blob = (args.zips / f"{year}.zip").read_bytes() if args.zips else download(url)
        current, series, member = read_inmet(blob, year, args.estacao)
        if station is not None and station != current:
            raise ValueError("Os metadados da estação mudaram entre os anos informados.")
        station = current
        all_series.append(series)
        sources.append({"ano": year, "url": url, "arquivo": member, "sha256": sha256(blob).hexdigest()})
    point = Point(station["longitude"], station["latitude"])
    station["no_municipio"] = bool(boundary.geometry.covers(point).any())
    values = pd.concat(all_series).sort_index()
    if not values.notna().any():
        raise ValueError("O recorte informado não contém registros válidos de precipitação.")
    metadata = {
        "estacao": station, "inicio": f"{sources[0]['ano']}-01-01",
        "fim": f"{sources[-1]['ano']}-12-31", "inmet": sources,
        "malha": {"url": MALHA, "sha256": sha256(boundary_blob).hexdigest()},
    }
    # Um único arquivo mantém os dados e a proveniência da mesma preparação juntos.
    metadata["limite"] = json.loads(boundary.to_json(drop_id=True))
    metadata["horario"] = [[date.isoformat(), float(value)] for date, value in values.dropna().items()]
    DATA.mkdir(exist_ok=True)
    temporary = DATA / "observatorio.json.tmp"
    temporary.write_text(json.dumps(metadata, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    temporary.replace(DATA / "observatorio.json")
    print(f"GeoClima: {values.notna().sum():,} medições válidas de {station['nome']} ({args.estacao}).")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--anos", type=int, nargs="+", default=[2024])
    parser.add_argument("--estacao", default="A728")
    parser.add_argument("--zips", type=Path, help="Pasta com os ZIPs originais do INMET, AAAA.zip.")
    parser.add_argument("--malha", type=Path, help="GeoJSON municipal original do IBGE.")
    arguments = parser.parse_args()
    arguments.estacao = arguments.estacao.upper()
    if not re.fullmatch(r"[A-Z]\d{3}", arguments.estacao):
        parser.error("Use o código da estação automática, por exemplo A728.")
    build(arguments)
