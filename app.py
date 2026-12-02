"""GeoClima · Atlas de análise climática e territorial."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
import gzip
import json
from zoneinfo import ZoneInfo
from urllib.error import URLError

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from analise_inundacoes import ANALYSES, DECRETO_CRISTINA, DECRETO_CRISTINA_NOV, DECRETO_SJC, PMRR_SJC
from area_urbana_sp import AREAS_URBANAS
from atualizar_chuva import RAW_DATA, ler_json
from camadas_sp import SGB_CATALOG, inundacao, ruas
from dados_atlas import CLASSES, HOURS, SGB_LAYER
from cartografia import BAIRROS_IBGE, RUAS_IBGE
from geoclima import CEMADEN, DATA, IBGE, INMET, SGB, summarize
from hidrografia import ANA, ANA_METADATA, HYDRO_COLOR, extract
from municipios_sp import MALHA_SP
from ocorrencias import ATLAS_MIDR, PERIODO_MIDR, REGISTROS_2026, consultar
from tempo_atual import OPEN_METEO, consultar_tempo

CRISTINA_IBGE = "https://www.ibge.gov.br/cidades-e-estados/mg/cristina.html"
GEOSANJA = "https://geo.sjc.sp.gov.br/"
PILOT_CITIES = {
    "São José dos Campos · SP": {
        "code": "3549904", "boundary": "limite_ibge.geojson", "ibge": IBGE,
        "population": "697.054", "area": "1.099,494", "center": (-23.08, -45.90, 8.8),
        "urban": (-23.20, -45.89, 10.9),
    },
    "Cristina · MG": {
        "code": "3120508", "boundary": "limite_cristina.geojson", "ibge": CRISTINA_IBGE,
        "population": "10.374", "area": "311,33", "center": (-22.22, -45.28, 9.6),
        "urban": (-22.21, -45.27, 12.4),
    },
}

st.set_page_config(page_title="GeoClima · Atlas climático e territorial", layout="wide")
st.markdown("""
<style>
.stApp {background: #eff4f2; color: #183732}
.block-container {padding-top: 2.65rem; max-width: 1480px}
.hero {background: linear-gradient(108deg,#133a36 0%,#1f645a 100%);
       padding: 1.35rem 1.8rem 1.45rem; border-radius: 1rem; margin-bottom: .9rem}
.brand {font: 700 2.8rem Georgia, serif; letter-spacing: -.045em; color:#fff}
.sub {font-size: .82rem; letter-spacing: .09em; color:#cce9e1; text-transform:uppercase}
.map-legend {border:1px solid #cbded8; border-radius:.55rem; padding:.65rem .8rem;
             margin:.25rem 0 .8rem; background:#f8fbf9; font-size:.82rem}
.map-legend strong {display:block; margin-bottom:.35rem}
.legend-items {display:flex; flex-wrap:wrap; gap:.3rem 1rem}
.legend-key {display:inline-block; vertical-align:middle; width:1.15rem; height:.65rem;
             margin-right:.35rem; border-radius:2px}
.legend-line {height:0; border-radius:0; border-top:2px solid}
[data-testid="stMetricValue"] {font-size: 1.65rem}
[data-testid="stMetricLabel"] {white-space: normal}
</style>
<div class="hero"><div class="brand">GeoClima</div>
<div class="sub">Atlas de análise climática e territorial</div></div>
""", unsafe_allow_html=True)


@st.cache_data
def load_snapshot(path, modified_at):
    if path.suffix == ".gz":
        return json.loads(gzip.decompress(path.read_bytes()))
    return json.loads(path.read_text(encoding="utf-8"))


def load_asset(filename):
    path = DATA / filename
    return load_snapshot(path, path.stat().st_mtime_ns) if path.exists() else None


@st.cache_data(ttl=1200, max_entries=24, show_spinner=False)
def load_rain_archive(filename):
    try:
        return ler_json(f"{RAW_DATA}/cemaden/{filename}.json", timeout=5)
    except (OSError, ValueError):
        return {}


def select_rain_capture(code, interval, original):
    if not interval:
        return None
    start, end = (day.isoformat() for day in interval)
    days = load_rain_archive("indice").get(code, []) if code.startswith("35") and end >= "2026-12-01" else []
    original_day = original["data_utc"] if original else ""
    for day in sorted({*days, original_day}, reverse=True):
        if not start <= day <= end:
            continue
        if day in days:
            records = load_rain_archive(day).get(code)
            if records:
                return {"data_utc": day, "leituras": records}
        if day == original_day:
            return original
    return None


@st.cache_data(ttl=900, max_entries=32, show_spinner="Carregando as camadas oficiais do mapa…")
def load_state_layers(code, name, boundary):
    with ThreadPoolExecutor(max_workers=2) as executor:
        tasks = {
            "Rios e córregos": executor.submit(extract, boundary, statewide=True),
            "Suscetibilidade a inundação": executor.submit(inundacao, name),
        }
        layers, failures = {"Ruas": ruas(code)}, []
        for label, task in tasks.items():
            try:
                layers[label] = task.result()
            except (OSError, URLError, ValueError, KeyError):
                layers[label] = None
                failures.append(label)
    return layers, failures


def named_waterways(waterways):
    ranks = {}
    for feature in (waterways or {}).get("features", []):
        props = feature["properties"]
        name = props.get("nome")
        if name:
            ranks[name] = max(ranks.get(name, 0), props.get("area_montante") or 0)
    return sorted(ranks, key=lambda name: (-ranks[name], name.casefold()))


def show_flood_analysis(municipality, interpretation, flood, waterways, records, has_midr, failures):
    st.subheader("Por que a área pode inundar?")
    st.caption(f"{municipality} · Síntese elaborada com IA a partir das fontes oficiais indicadas.")
    if interpretation:
        for title, description in interpretation["findings"]:
            st.markdown(f"**{title}.** {description}")
        st.caption(interpretation["limit"])
        return

    features = (flood or {}).get("features", [])
    if features:
        source = flood.get("fonte", SGB_LAYER)
        classes = ", ".join(label.lower() for label in CLASSES
                            if any(feature["properties"]["classe"] == label for feature in features))
        st.markdown(f"**Terrenos suscetíveis.** A carta integrada identifica áreas de suscetibilidade {classes}. "
                    "Em áreas baixas junto aos cursos d’água, a cheia pode se espalhar além do leito. "
                    f"Use os polígonos do mapa para localizar as áreas classificadas. [Cartografia do SGB]({source})")
    else:
        coverage = ("A camada do SGB está temporariamente indisponível."
                    if "Suscetibilidade a inundação" in failures else
                    "A camada integrada do SGB não tem polígonos para este município.")
        st.markdown(f"**Locais suscetíveis.** {coverage} A identificação das áreas requer cartografia local. "
                    f"[Catálogo de cartas do SGB]({SGB_CATALOG})")

    courses = named_waterways(waterways)[:3]
    if courses:
        st.markdown(f"**Cursos d’água no recorte municipal.** A ANA mapeia {', '.join(courses)}. "
                    "Se a vazão de um curso superar a capacidade do leito, a água pode atingir terrenos vizinhos. "
                    f"A hidrografia mostra o traçado dos rios e córregos. [Base da ANA]({ANA})")

    kinds = {"alaga": "alagamento", "inunda": "inundação", "enxurr": "enxurrada"}
    counts = Counter(kinds[prefix] for record in records for prefix in kinds
                     if record["tipo"].casefold().startswith(prefix))
    if counts:
        summary = ", ".join(f"{kind} ({counts[kind]})" for kind in kinds.values() if counts[kind])
        st.markdown(f"**Histórico municipal.** O catálogo integrado registra {summary}. "
                    "Consulte Acontecimentos registrados para ver as datas e os documentos. "
                    f"[Atlas Digital de Desastres · MIDR]({ATLAS_MIDR})")
    elif has_midr:
        st.caption(f"O catálogo integrado não trouxe registros dessas tipologias para o município. [MIDR]({ATLAS_MIDR})")

    st.markdown("**Drenagem urbana.** Durante chuva intensa, ruas e outras superfícies impermeáveis podem "
                "concentrar a água mais depressa do que a rede pluvial consegue escoar, especialmente em pontos baixos. "
                "[Defesa Civil do Ceará](https://www.defesacivil.ce.gov.br/como-agir-em-caso-de-desastres/inundacao/)")
    st.caption("A síntese cobre todo o município. A causa de um episódio específico exige dados locais de chuva, "
               "nível dos rios, drenagem e registros de campo.")


def map_figure(boundary, station, flood, streets, neighborhoods, waterways, highlighted, viewport):
    figure = go.Figure()
    if boundary:
        for feature in boundary["features"]:
            geometry = feature["geometry"]
            polygons = geometry["coordinates"]
            if geometry["type"] == "Polygon":
                polygons = [polygons]
            longitude, latitude = [], []
            for polygon in polygons:
                for ring in polygon:
                    xs, ys = zip(*ring)
                    longitude.extend([*xs, None])
                    latitude.extend([*ys, None])
            figure.add_trace(go.Scattermap(
                lon=longitude, lat=latitude, mode="lines", fill="toself",
                fillcolor="rgba(60,147,126,.08)",
                line=dict(color="#287763", width=2),
                name="Limite municipal · IBGE", hoverinfo="skip",
            ))
    if flood:
        for label, color in CLASSES.items():
            features = [dict(feature, id=str(index))
                        for index, feature in enumerate(flood["features"])
                        if feature["properties"]["classe"] == label]
            if not features:
                continue
            figure.add_trace(go.Choroplethmap(
                geojson={"type": "FeatureCollection", "features": features},
                locations=[feature["id"] for feature in features], z=[1] * len(features),
                colorscale=[[0, color], [1, color]], showscale=False, showlegend=True,
                name=label, marker=dict(line=dict(width=0), opacity=.88),
                hovertemplate=f"Suscetibilidade {label.lower()}<extra>SGB</extra>",
            ))
    if station:
        locality = "dentro do município" if station["no_municipio"] else "fora do município"
        figure.add_trace(go.Scattermap(
            lon=[station["longitude"]], lat=[station["latitude"]], mode="markers",
            marker=dict(size=15, color="#aa5d31"),
            name=f"{station['nome']} · {station['codigo']}",
            hovertemplate=f"{station['nome']} ({station['codigo']})<br>{locality}<extra>INMET</extra>",
        ))
    if not figure.data:
        figure.add_annotation(text="Limite municipal indisponível nesta instalação.", showarrow=False)
    layers = []
    if streets:
        layers.append(dict(sourcetype="geojson", source=streets, type="line",
                           color="#717d85", opacity=.73, line=dict(width=1)))
    if neighborhoods:
        layers.append(dict(sourcetype="geojson", source=neighborhoods, type="line",
                           color="#744784", opacity=.92, line=dict(width=2, dash=[2, 1])))
    if waterways:
        layers.append(dict(sourcetype="geojson", source=waterways, type="line",
                           color=HYDRO_COLOR, opacity=.68, line=dict(width=1.25)))
    if highlighted:
        layers.append(dict(sourcetype="geojson", source=highlighted, type="line",
                           color="#004459", opacity=1, line=dict(width=4)))
    lat, lon, zoom = viewport
    figure.update_layout(
        map=dict(style="white-bg", center=dict(lat=lat, lon=lon), zoom=zoom, layers=layers),
        margin=dict(l=0, r=0, t=0, b=0), height=470, paper_bgcolor="#f8fbf9",
        showlegend=False,
    )
    return figure


def map_legend(streets, neighborhoods, flood, station, waterways):
    items = [("Limite municipal", "#287763", True)]
    if streets:
        items.append(("Ruas · faces de quadra", "#717d85", True))
    if neighborhoods:
        items.append(("Divisa de bairro", "#744784", True))
    if waterways:
        items.append(("Rios e córregos · ANA", HYDRO_COLOR, True))
    if station:
        items.append(("Estação INMET", "#aa5d31", False))

    def key(item):
        label, color, line = item
        symbol = (f'class="legend-key legend-line" style="border-color:{color}"' if line
                  else f'class="legend-key" style="background:{color}"')
        return f'<span><i {symbol} aria-hidden="true"></i>{label}</span>'

    base = "".join(map(key, items))
    html = f'<div class="map-legend"><strong>Legenda</strong><div class="legend-items">{base}</div>'
    if flood:
        classes = "".join(key((label, color, False)) for label, color in CLASSES.items())
        html += ('<strong style="margin-top:.5rem">Suscetibilidade a inundação · SGB</strong>'
                 f'<div class="legend-items">{classes}</div>')
    st.markdown(html + "</div>", unsafe_allow_html=True)


def rainfall_chart(table, monthly):
    figure = go.Figure()
    dates = table.index.strftime("%Y-%m" if monthly else "%Y-%m-%d")
    figure.add_bar(x=dates, y=table["chuva_mm"], name="Precipitação",
                   marker_color="#287763", hovertemplate="%{x}<br>%{y:.1f} mm<extra></extra>")
    incomplete = table["chuva_mm"].isna()
    if incomplete.any():
        figure.add_scatter(x=dates[incomplete], y=[0] * incomplete.sum(), mode="markers",
                           marker=dict(symbol="x", color="#aa5d31", size=8),
                           name="Período incompleto",
                           hovertemplate="%{x}<br>Período incompleto<extra></extra>")
    figure.update_layout(
        yaxis=dict(title="Precipitação (mm)", rangemode="tozero", gridcolor="#deebe6",
                   range=[0, 1] if table["chuva_mm"].fillna(0).max() == 0 else None),
        xaxis=dict(type="category", nticks=8), margin=dict(t=18, l=0, r=8, b=0),
        height=295, paper_bgcolor="#f8fbf9", plot_bgcolor="#f8fbf9",
        legend=dict(orientation="h", yanchor="bottom", y=1.01),
    )
    return figure


def br(value):
    return f"{value:,.1f}".replace(",", "_").replace(".", ",").replace("_", ".")


def show_cemaden(capture):
    records = capture["leituras"]
    date = pd.Timestamp(capture["data_utc"])
    st.markdown(f"**Chuva observada em {date:%d/%m/%Y}** · Cemaden")
    window = st.selectbox("Janela do acumulado", HOURS, index=2, format_func=lambda h: f"{h} horas")
    data = pd.DataFrame({
        "Estação": [row["nome"] for row in records],
        "Fim da janela (UTC)": [row["fim_utc"].replace("T", " ") for row in records],
        "Acumulado (mm)": [row["mm"][str(window)] for row in records],
    })
    observed = data.dropna(subset=["Acumulado (mm)"]).sort_values("Acumulado (mm)")
    valid, maximum = st.columns(2)
    valid.metric("Estações com dados", f"{len(observed)} de {len(data)}")
    maximum.metric("Maior valor observado",
                   f"{br(observed['Acumulado (mm)'].max())} mm" if not observed.empty else "—")
    if not observed.empty:
        figure = go.Figure(go.Bar(
            x=observed["Acumulado (mm)"], y=observed["Estação"], orientation="h",
            customdata=observed["Fim da janela (UTC)"], marker_color="#208475",
            hovertemplate="%{y}<br>%{x:.2f} mm<br>%{customdata} UTC<extra>Cemaden</extra>",
        ))
        figure.update_layout(
            height=max(250, len(observed) * 26 + 63), xaxis_title="Precipitação (mm)",
            xaxis=dict(rangemode="tozero", gridcolor="#dfeae5", automargin=True),
            yaxis=dict(automargin=True),
            margin=dict(l=4, r=16, t=8, b=46), paper_bgcolor="#f8fbf9", plot_bgcolor="#f8fbf9",
        )
        st.plotly_chart(figure, width="stretch", theme=None, config={"displaylogo": False})
    st.caption("Última leitura arquivada de cada estação no dia exibido. Cada janela termina no seu horário em UTC. "
               "Registros ausentes aparecem em branco na tabela.")
    with st.expander("Leituras e horários por estação"):
        st.dataframe(data.sort_values("Estação"), hide_index=True)
        st.download_button("Baixar recorte (CSV)", data.to_csv(index=False).encode("utf-8"),
                           f"geoclima-cemaden-{date:%Y-%m-%d}-{window}h.csv", "text/csv")


def period_text(start, end):
    return f"{start:%d/%m/%Y}" if start == end else f"{start:%d/%m/%Y} a {end:%d/%m/%Y}"


def show_events(records, code, interval, has_midr):
    st.subheader("Acontecimentos registrados")
    if interval is None:
        st.info("Selecione uma data no calendário para consultar as ocorrências.")
        return
    start, end = interval
    events = consultar(records, code, start, end)
    st.caption(period_text(start, end))
    if not events:
        st.info("Nenhum registro encontrado para esta seleção nas fontes integradas.")
    else:
        count = len(events)
        st.markdown(f"**{count} {'registro encontrado' if count == 1 else 'registros encontrados'}**")
        for event in events:
            event_date = period_text(date.fromisoformat(event["inicio"]), date.fromisoformat(event["fim"]))
            with st.container(border=True):
                st.markdown(f"**{event['tipo']}**")
                reference = event.get("data_referencia", "Data da ocorrência")
                st.caption(f"{event_date} · {reference}")
                if event.get("resumo"):
                    st.markdown(event["resumo"])
                details = [value for value in [
                    f"COBRADE {event['cobrade']}" if event.get("cobrade") else "",
                    f"Protocolo {event['protocolo']}" if event.get("protocolo") else "",
                ] if value]
                if details:
                    st.caption(" · ".join(details))
                st.markdown(f"[{event['fonte']}]({event['url']})")
    if has_midr:
        st.caption(f"Base consolidada do MIDR, {PERIODO_MIDR[0]}–{PERIODO_MIDR[1]}, e documentos oficiais selecionados de 2026. "
                   "O catálogo cobre registros municipais e pode omitir episódios sem registro ou fora das fontes consultadas.")
    else:
        st.caption("Os documentos municipais e estaduais selecionados estão disponíveis. A base consolidada do MIDR ainda não foi carregada.")

    if records:
        with st.expander(f"Histórico do município · {len(records)} registros"):
            st.caption("Use as datas abaixo no calendário para abrir os detalhes de um registro.")
            history = [{"Data": period_text(date.fromisoformat(event["inicio"]), date.fromisoformat(event["fim"])),
                        "Ocorrência": event["tipo"], "Fonte": event["url"]} for event in records]
            st.dataframe(history, hide_index=True, width="stretch",
                         column_config={"Fonte": st.column_config.LinkColumn("Fonte", display_text="Consultar")})
    elif has_midr:
        st.caption("O catálogo integrado não tem registros para este município em nenhuma data disponível.")


state_cities = load_asset("municipios_sp_2025.json.gz") or {}
cities = dict(sorted((state_cities | PILOT_CITIES).items()))
location_control, date_control = st.columns([1.08, 1], gap="medium")
with location_control:
    names = list(cities)
    selected = st.selectbox("Município", names, index=names.index("São José dos Campos · SP"))
city = cities[selected]
code = city["code"]
is_sjc = code == "3549904"
official_events = load_asset("ocorrencias_midr.json")
records = sorted((item for item in [*((official_events or {}).get("ocorrencias", [])), *REGISTROS_2026]
                  if item["municipio"] == code), key=lambda item: item["inicio"], reverse=True)
today = datetime.now(ZoneInfo("America/Sao_Paulo")).date()
last_documented = records[0] if records else None
default_day = date.fromisoformat(last_documented["inicio"]) if last_documented else today
with date_control:
    dates = st.date_input("Data da pesquisa", value=(default_day, default_day),
                          min_value=date(PERIODO_MIDR[0], 1, 1), max_value=max(today, default_day),
                          format="DD/MM/YYYY", key=f"event-dates-{code}")
    event_interval = (dates[0], dates[-1]) if dates else None
    st.caption("Escolha um dia ou duas datas para consultar um intervalo.")
dataset = (load_asset("observatorio.json") or {}) if is_sjc else {}
atlas = (load_asset("atlas_oficial.json") or {}) if is_sjc else {}
original_capture = atlas.get("cemaden")
capture = select_rain_capture(code, event_interval, original_capture)
if capture:
    captured_day = date.fromisoformat(capture["data_utc"])
flood = atlas.get("sgb", {}).get("geometria")
boundary = dataset.get("limite") or city.get("limite")
if boundary is None:
    boundary = load_asset(city["boundary"])
streets = load_asset(f"{code}-ruas.geojson.gz")
neighborhoods = load_asset(f"{code}-bairros.geojson.gz")
waterways = load_asset(f"{code}-rios.geojson.gz")
interpretation = ANALYSES.get(code)
state_layer_failures = []
if not interpretation and boundary:
    state_layers, state_layer_failures = load_state_layers(code, selected.removesuffix(" · SP"), boundary)
    streets = state_layers["Ruas"]
    waterways = state_layers["Rios e córregos"]
    flood = state_layers["Suscetibilidade a inundação"]
    neighborhoods = (load_asset("bairros_sp.json.gz") or {}).get(code)
urban_centers = load_asset("sedes_sp.json") or {}
urban_view = city.get("urban") or urban_centers.get(code)
station = dataset.get("estacao")

territory, analysis = st.columns([1.13, 1], gap="medium")
with territory:
    with st.container(border=True):
        st.subheader("Mapa do território")
        zoom_to = "Município inteiro"
        if urban_view:
            zoom_to = st.radio("Enquadramento", ["Área urbana", "Município inteiro"],
                               horizontal=True, key=f"view-{code}")
        city_layers = {"Ruas": streets, "Bairros": neighborhoods, "Rios e córregos": waterways,
                       "Suscetibilidade a inundação": flood}
        available = [name for name, layer in city_layers.items() if layer and layer.get("features")]
        visible = st.multiselect("Camadas do mapa", available,
                                 default=available, key=f"map-layers-{code}",
                                 placeholder="Selecione as camadas")
        shown_streets = streets if "Ruas" in visible else None
        shown_neighborhoods = neighborhoods if "Bairros" in visible else None
        shown_flood = flood if "Suscetibilidade a inundação" in visible else None
        shown_waterways = waterways if "Rios e córregos" in visible else None
        highlighted = None
        if shown_waterways:
            named = sorted({feature["properties"]["nome"] for feature in waterways["features"]
                            if feature["properties"]["nome"]})
            course = st.selectbox("Destacar curso d’água", named, index=None,
                                  placeholder="Selecione um rio ou córrego", key=f"river-{code}",
                                  help="Cursos d’água com nome na base hidrográfica da Agência Nacional "
                                       "de Águas e Saneamento Básico (ANA) que cruzam o município "
                                       "ou passam pelo seu limite. A seleção destaca o traçado no mapa.")
            if course:
                highlighted = {"type": "FeatureCollection", "features": [
                    feature for feature in waterways["features"] if feature["properties"]["nome"] == course
                ]}
        viewport = urban_view if zoom_to == "Área urbana" else city["center"]
        st.plotly_chart(map_figure(boundary, station, shown_flood, shown_streets, shown_neighborhoods,
                                   shown_waterways, highlighted, viewport),
                        key=f"map-{code}-{zoom_to}", width="stretch", theme=None,
                        config={"scrollZoom": True, "displaylogo": False})
        map_legend(shown_streets, shown_neighborhoods, shown_flood, station, shown_waterways)
        if shown_flood and shown_flood.get("escala"):
            st.caption(f"Suscetibilidade a inundação · Carta municipal do SGB/IPT, 2018, escala "
                       f"{shown_flood['escala']}. [Carta original]({shown_flood['fonte']})")
        if interpretation:
            st.markdown("**Principais cursos d’água**")
            source_title, source_url = interpretation["courses_source"]
            st.markdown(f"{interpretation['courses']} [{source_title}]({source_url})")
            st.caption("Cartografia de referência · IBGE. Faces de ruas e bairros do Censo 2022, onde disponíveis.")
        else:
            st.caption("Limite municipal simplificado · Malha Municipal Digital do IBGE, 2025.")
            if urban_view:
                st.caption(f"Área urbana · enquadramento da maior área urbanizada mapeada no município. [IBGE, 2022]({AREAS_URBANAS})")
            if streets:
                st.caption("Ruas · faces de logradouros do Censo 2022, com cobertura variável.")
            names = named_waterways(waterways)
            st.markdown("**Principais cursos d’água**")
            if names:
                st.markdown(f"{', '.join(names[:8])}. [Cartografia da ANA]({ANA})")
            elif "Rios e córregos" not in state_layer_failures:
                st.caption("O recorte consultado não retornou cursos d’água com nome.")
            if state_layer_failures:
                st.info(f"Consulta temporariamente indisponível: {', '.join(state_layer_failures)}.")
            if "Suscetibilidade a inundação" not in state_layer_failures and not (flood or {}).get("features"):
                st.caption("Sem polígonos para este município na camada integrada. "
                           "Essa lacuna não indica ausência de suscetibilidade. "
                           f"[Consultar cartas do SGB]({SGB_CATALOG})")
            if not (streets or {}).get("features"):
                st.caption("A base de faces de logradouros não retornou ruas para este município.")
        if "Bairros" not in available:
            if is_sjc:
                st.caption(f"Divisas de bairro indisponíveis na malha consultada do IBGE. [Portal GeoSanja]({GEOSANJA})")
            else:
                st.caption("Divisas de bairro indisponíveis na malha consultada do IBGE.")
        if code == "3120508":
            st.caption("A camada de suscetibilidade a inundação consultada no SGB não retornou polígonos para Cristina.")
        if "population" in city:
            population, area = st.columns(2)
            population.metric("População · Censo 2022", city["population"])
            area.metric("Área do município · 2025", f"{city['area']} km²")
            st.markdown(f"[Perfil municipal no IBGE]({city['ibge']})")
        else:
            st.metric("Área do município · 2025", f"{city['area']} km²")
            st.markdown(f"[Malha Municipal do IBGE · São Paulo]({MALHA_SP})")

@st.cache_data(ttl=1200, max_entries=128, show_spinner=False)
def load_current_weather(latitude, longitude):
    return consultar_tempo(latitude, longitude)


@st.fragment(run_every="20m")
def show_current_weather(latitude, longitude, municipality, urban_point):
    with st.container(border=True):
        st.subheader("Tempo agora")
        st.caption(municipality)
        try:
            reference, condition, readings = load_current_weather(latitude, longitude)
        except (OSError, ValueError, KeyError, TypeError):
            st.info("Tempo atual temporariamente indisponível.")
            return
        st.markdown(f"**{condition}**")
        for values in (readings[:2], readings[2:]):
            for column, (label, value, unit) in zip(st.columns(2), values):
                column.metric(label, f"{br(value)} {unit}" if value is not None else "—")
        point = "na área urbana" if urban_point else "no ponto de referência do município"
        st.caption(f"{reference:%d/%m/%Y às %H:%M} · horário de Brasília. "
                   f"Estimativa de modelo para um ponto {point}. [Open-Meteo]({OPEN_METEO})")


with analysis:
    latitude, longitude, _ = urban_view or city["center"]
    show_current_weather(round(latitude, 4), round(longitude, 4), selected, bool(urban_view))
    with st.container(border=True):
        show_events(records, code, event_interval, bool(official_events))
    with st.container(border=True):
        st.subheader("Observatório Histórico de Chuvas")
        capture_matches = bool(capture and event_interval and event_interval[0] <= captured_day <= event_interval[1])
        if capture_matches:
            show_cemaden(capture)
        if not event_interval:
            st.info("Selecione uma data no calendário para consultar a chuva.")
        elif not dataset:
            if not capture_matches:
                st.info("Não há dados de chuva por estação para esta seleção nas séries carregadas.")
        else:
            label = f"{station['nome'].title()} ({station['codigo']}) · INMET"
            st.markdown(f"**{label}**")
            if not station["no_municipio"]:
                st.caption("Estação regional fora do limite municipal. As medições descrevem o local da estação.")
            first = pd.Timestamp(dataset["inicio"]).date()
            last = pd.Timestamp(dataset["fim"]).date()
            interval = (max(first, event_interval[0]), min(last, event_interval[1]))
            if interval[0] > interval[1]:
                if not capture_matches:
                    st.info("Este período está fora da série anual carregada.")
            else:
                scale = st.radio("Agrupar por", ["Dia", "Mês"], horizontal=True)
                if interval != event_interval:
                    st.caption(f"Série disponível para {period_text(*interval)} no período selecionado.")
                hourly = pd.DataFrame(dataset["horario"], columns=["data", "chuva_mm"])
                series = hourly.set_index(pd.to_datetime(hourly["data"], utc=True))["chuva_mm"]
                daily, monthly = summarize(series, *interval)
                count = int(daily["chuva_mm"].count())
                coverage = 100 * daily["horas_validas"].sum() / (24 * len(daily))
                measured = daily["chuva_mm"].max()
                complete_total = daily["chuva_mm"].sum(min_count=len(daily))
                total, peak, cover = st.columns(3)
                total.metric("Total do período", f"{br(complete_total)} mm" if pd.notna(complete_total) else "—")
                peak.metric("Maior dia completo", f"{br(measured)} mm" if count else "—")
                cover.metric("Horas válidas", f"{br(coverage)}%")
                st.plotly_chart(rainfall_chart(monthly if scale == "Mês" else daily, scale == "Mês"),
                                width="stretch", theme=None, config={"displaylogo": False})
                st.caption(f"{count} de {len(daily)} dias completos · {interval[0]:%d/%m/%Y} a {interval[1]:%d/%m/%Y} · UTC")
                st.download_button("Baixar série diária (CSV)",
                                   daily.rename_axis("data_utc").to_csv().encode("utf-8"),
                                   "geoclima-chuva-diaria.csv", "text/csv")
                if scale == "Mês":
                    st.caption("Um mês aparece com total quando está inteiramente selecionado e tem todas as horas válidas.")

    with st.container(border=True):
        show_flood_analysis(selected, interpretation, flood, waterways, records, bool(official_events),
                            state_layer_failures)

with st.expander("Fontes e metodologia"):
    st.markdown(f"**Cemaden** · Acumulados brutos de pluviômetros publicados em UTC. O painel mostra "
                f"a última leitura arquivada de cada estação no dia, com atualização prevista a cada "
                f"20 minutos para estações paulistas disponíveis. [Mapa Interativo]({CEMADEN})")
    st.markdown(f"**MIDR / S2iD** · Histórico municipal consolidado de 1991 a 2025, filtrado pela data "
                f"do evento. Documentos oficiais selecionados complementam o ano de 2026. "
                f"[Base pública do Atlas Digital]({ATLAS_MIDR})")
    if interpretation:
        st.markdown(f"**IBGE** · Limite municipal simplificado via API, população do Censo 2022 e área territorial "
                    f"de 2025. As faces de logradouros representam trechos de quadra levantados no censo. "
                    f"A cobertura varia fora das áreas urbanizadas. [Perfil municipal]({city['ibge']}) · "
                    f"[Logradouros]({RUAS_IBGE}) · [Bairros]({BAIRROS_IBGE})")
    else:
        st.markdown(f"**IBGE** · Limite municipal simplificado e área territorial da Malha Municipal "
                    f"Digital de 2025. [Dados territoriais]({MALHA_SP}) · [Logradouros do Censo 2022]({RUAS_IBGE}) "
                    f"· [Malha de bairros]({BAIRROS_IBGE})")
        if flood and flood["features"]:
            years = sorted({str(feature["properties"]["ano"]) for feature in flood["features"]
                            if feature["properties"].get("ano")})
            edition = f" Ano da cartografia: {', '.join(years)}." if years else ""
            source = flood.get("fonte", SGB_LAYER)
            st.markdown(f"**SGB** · Polígonos de suscetibilidade a inundação, com classes oficiais.{edition} "
                        f"[Cartografia original]({source})")
    if waterways:
        if waterways.get("fonte") == ANA:
            st.markdown(f"**ANA** · Base Hidrográfica Ottocodificada Multiescalas, versão 6.2.4, "
                        f"recortada pelo limite municipal do IBGE. O serviço identifica os trechos com "
                        f"versão de 11/10/2022 e a nota técnica da ANA documenta a BHO 6 em 2024. "
                        f"[Metadados]({ANA_METADATA}) · [Serviço hidrográfico]({ANA})")
            if not interpretation:
                st.caption("O recorte estadual mostra trechos com nome próprio ou área de contribuição a montante de pelo menos 5 km².")
        else:
            st.markdown(f"**ANA** · BHO 2017, escala 1:50.000, recortada pelo limite municipal "
                        f"do IBGE. [Serviço hidrográfico]({waterways['fonte']})")
    if is_sjc:
        st.markdown(f"""
- **INMET** · Precipitação horária observada em estação automática. Os arquivos anuais contêm dados brutos. Um total diário exige 24 horas válidas e um total mensal exige todos os dias do calendário. O zero medido é preservado e lacunas permanecem ausentes. [Dados históricos oficiais]({INMET})
- **SGB/CPRM** · Camada vetorial de suscetibilidade a inundação com ano 2019 no atributo do serviço. Geometria simplificada na consulta para visualização. Classes oficiais para análise territorial em escala de planejamento. [Camada oficial]({SGB_LAYER}) · [Carta municipal de 2015]({SGB})
- **Prefeitura e IPT** · O PMRR (relatório de 2025, aprovado em março de 2026) embasa a análise de inundações. O mapa exibe a camada de suscetibilidade do SGB de 2019. [Relatório técnico]({PMRR_SJC}) · [Decreto de aprovação]({DECRETO_SJC})
""")
    elif code == "3120508":
        st.markdown(f"**Cristina** · O decreto municipal de novembro documenta a inundação do Rio Lambari. "
                    f"O decreto estadual de janeiro registra um episódio anterior de enxurradas. "
                    f"[Decreto municipal de novembro]({DECRETO_CRISTINA_NOV}) · "
                    f"[Decreto estadual de janeiro]({DECRETO_CRISTINA})")
    if dataset:
        for source in dataset["inmet"]:
            st.markdown(f"[Arquivo INMET {source['ano']}]({source['url']}) · `{source['arquivo']}`")
