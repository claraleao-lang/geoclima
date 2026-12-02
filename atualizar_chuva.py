"""Arquiva a leitura mais recente de cada estação Cemaden por dia em UTC."""

import argparse
from datetime import datetime, timedelta, timezone
import json
from math import isfinite
from pathlib import Path
from urllib.request import urlopen

from dados_atlas import CEMADEN_JSON, HOURS

RAW_DATA = "https://raw.githubusercontent.com/claraleao-lang/geoclima/dados-clima"


def ler_json(url, timeout=25):
    with urlopen(url, timeout=timeout) as response:
        return json.load(response)


def atualizar(stations, folder, now):
    days = {}
    for row in stations:
        code = str(row.get("codibge", ""))
        name = str(row.get("nomeestacao") or "").strip()
        if (len(code) != 7 or not code.isdecimal() or not code.startswith("35")
                or str(row.get("tipoestacao")) != "1" or not name
                or name.casefold().startswith("teste") or row.get("idestacao") is None):
            continue
        try:
            stamp = datetime.strptime(row.get("datahoraUltimovalor") or "", "%d/%m/%y %H:%M").replace(tzinfo=timezone.utc)
        except ValueError:
            continue
        if stamp.date() < (now - timedelta(days=1)).date() or stamp > now + timedelta(minutes=5):
            continue
        values = {}
        for hour in HOURS:
            value = row.get(f"acc{hour}hr")
            values[str(hour)] = (value if type(value) in (int, float) and isfinite(value) and value >= 0
                                 else None)
        if all(value is None for value in values.values()):
            continue
        item = {"id": row["idestacao"], "nome": name,
                "fim_utc": stamp.isoformat(timespec="minutes"), "mm": values}
        municipal = days.setdefault(stamp.date().isoformat(), {}).setdefault(code, {})
        key = str(item["id"])
        if key not in municipal or item["fim_utc"] >= municipal[key]["fim_utc"]:
            municipal[key] = item
    if not days:
        raise ValueError("O Cemaden não retornou leituras recentes utilizáveis para São Paulo.")
    folder.mkdir(parents=True, exist_ok=True)
    for day, incoming in sorted(days.items()):
        file = folder / f"{day}.json"
        current = json.loads(file.read_text(encoding="utf-8")) if file.exists() else {}
        for code, stations in incoming.items():
            known = {str(item["id"]): item for item in current.get(code, [])}
            for key, item in stations.items():
                if key not in known or item["fim_utc"] >= known[key]["fim_utc"]:
                    known[key] = item
            current[code] = [known[key] for key in sorted(known)]
        write(file, current)
    index = {}
    for file in sorted(folder.glob("????-??-??.json")):
        for code in json.loads(file.read_text(encoding="utf-8")):
            index.setdefault(code, []).append(file.stem)
    write(folder / "indice.json", index)
    print(f"Dados recentes de {len(set().union(*(set(cities) for cities in days.values())))} municípios.")


def write(file, content):
    temporary = file.with_suffix(".tmp")
    temporary.write_text(json.dumps(content, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                                    allow_nan=False) + "\n", encoding="utf-8")
    temporary.replace(file)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--saida", required=True, type=Path)
    args = parser.parse_args()
    atualizar(ler_json(CEMADEN_JSON), args.saida, datetime.now(timezone.utc))
