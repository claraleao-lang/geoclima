"""Condições atuais de modelo para um ponto de referência do município."""

from datetime import datetime
import json
from urllib.parse import urlencode
from urllib.request import urlopen

OPEN_METEO = "https://open-meteo.com/en/docs"
ENDPOINT = "https://api.open-meteo.com/v1/forecast"
METRICS = (
    ("temperature_2m", "Temperatura", "°C"),
    ("apparent_temperature", "Sensação térmica", "°C"),
    ("relative_humidity_2m", "Umidade", "%"),
    ("wind_speed_10m", "Vento", "km/h"),
)
CONDITIONS = {
    0: "Céu limpo", 1: "Predominantemente limpo", 2: "Parcialmente nublado", 3: "Encoberto",
    45: "Nevoeiro", 48: "Nevoeiro com geada",
    51: "Garoa leve", 53: "Garoa moderada", 55: "Garoa intensa",
    56: "Garoa congelante leve", 57: "Garoa congelante intensa",
    61: "Chuva leve", 63: "Chuva moderada", 65: "Chuva forte",
    66: "Chuva congelante leve", 67: "Chuva congelante forte",
    71: "Neve leve", 73: "Neve moderada", 75: "Neve intensa", 77: "Grãos de neve",
    80: "Pancadas leves", 81: "Pancadas moderadas", 82: "Pancadas fortes",
    85: "Pancadas leves de neve", 86: "Pancadas fortes de neve",
    95: "Trovoada", 96: "Trovoada com granizo leve", 99: "Trovoada com granizo forte",
}


def consultar_tempo(latitude, longitude):
    query = urlencode({
        "latitude": latitude,
        "longitude": longitude,
        "timezone": "America/Sao_Paulo",
        "current": ",".join(["weather_code", *(field for field, _, _ in METRICS)]),
    })
    with urlopen(f"{ENDPOINT}?{query}", timeout=6) as response:
        current = json.load(response)["current"]
    reference = datetime.fromisoformat(current["time"])
    readings = [(label, current[field], unit) for field, label, unit in METRICS]
    condition = CONDITIONS.get(current["weather_code"], "Condição indisponível")
    return reference, condition, readings
