"""Importa o histórico oficial do MIDR e consulta ocorrências por município e data."""

import argparse
import csv
from datetime import datetime
import json
from pathlib import Path

from analise_inundacoes import DECRETO_CRISTINA, DECRETO_CRISTINA_NOV
from geoclima import DATA

ATLAS_MIDR = "https://atlasdigital.mdr.gov.br/paginas/downloads.xhtml"
ARQUIVO_MIDR = "https://atlasdigital.mdr.gov.br/arquivos/2026/BD_Atlas_1991_2025_v1.1_2026.08.06_Consolidado.csv"
PERIODO_MIDR = (1991, 2025)
MUNICIPIOS_PILOTO = {"3549904", "3120508"}
REGISTROS_2026 = [
    {
        "municipio": "3549904", "inicio": "2026-01-16", "fim": "2026-01-16",
        "tipo": "Chuva intensa", "fonte": "Prefeitura de São José dos Campos",
        "url": "https://www.sjc.sp.gov.br/noticias/2026/janeiro/17/atuacao-rapida-garante-limpeza-da-cidade-apos-chuva-intensa/",
        "resumo": "A Prefeitura registrou ocorrências após a chuva da noite de 16 de janeiro e informou ações de vistoria e desobstrução de vias e bocas de lobo.",
    },
    {
        "municipio": "3549904", "inicio": "2026-01-27", "fim": "2026-01-28",
        "tipo": "Chuvas intensas e ventos", "fonte": "Prefeitura de São José dos Campos",
        "url": "https://www.sjc.sp.gov.br/noticias/2026/janeiro/28/prefeitura-atua-de-forma-integrada-apos-chuvas-intensas/",
        "resumo": "A Prefeitura registrou quedas de árvores e galhos em vários pontos. Em sua nota sobre o episódio, informou 43 mm de chuva.",
    },
    {
        "municipio": "3120508", "inicio": "2026-01-27", "fim": "2026-01-27",
        "tipo": "Enxurradas", "fonte": "Governo de Minas Gerais · Decreto nº 74/2026",
        "data_referencia": "Data da declaração municipal de emergência",
        "url": DECRETO_CRISTINA,
        "resumo": "O decreto estadual de 30 de janeiro reconheceu a emergência declarada pelo município em 27 de janeiro. O dia mostrado é a data do ato municipal.",
    },
    {
        "municipio": "3120508", "inicio": "2026-11-24", "fim": "2026-11-24",
        "tipo": "Inundação · Rio Lambari", "fonte": "Prefeitura de Cristina · Decreto nº 2.075/2026",
        "url": DECRETO_CRISTINA_NOV,
        "resumo": "O decreto municipal registra o transbordamento do Rio Lambari após chuva intensa e pontos onde a drenagem pluvial foi insuficiente.",
    },
]


def consultar(registros, municipio, inicio, fim):
    return [item for item in registros if item["municipio"] == municipio
            and item["inicio"] <= fim.isoformat() and item["fim"] >= inicio.isoformat()]


def importar(csv_path):
    registros = []
    vistos = set()
    with csv_path.open(encoding="cp1252", newline="") as source:
        reader = csv.DictReader(source, delimiter=";")
        required = {"Cod_IBGE_Mun", "Data_Evento", "descricao_tipologia", "Cod_Cobrade", "Protocolo_S2iD"}
        if not required.issubset(reader.fieldnames or ()):
            raise ValueError("O CSV precisa conter os campos do Atlas Digital do MIDR.")
        for row in reader:
            code = row["Cod_IBGE_Mun"].strip()
            if not (code.isdecimal() and len(code) == 7 and code.startswith("35")) and code != "3120508":
                continue
            stamp = datetime.strptime(row["Data_Evento"].strip(), "%d/%m/%Y").date()
            if not PERIODO_MIDR[0] <= stamp.year <= PERIODO_MIDR[1]:
                raise ValueError(f"Registro fora da edição esperada: {stamp}.")
            protocol = row["Protocolo_S2iD"].strip()
            cobrade = row["Cod_Cobrade"].strip()
            identity = (code, stamp, protocol, cobrade)
            if identity in vistos:
                continue
            vistos.add(identity)
            registros.append({
                "municipio": code, "inicio": stamp.isoformat(), "fim": stamp.isoformat(),
                "tipo": row["descricao_tipologia"].strip(), "cobrade": cobrade,
                "protocolo": protocol, "fonte": "Atlas Digital de Desastres no Brasil · MIDR",
                "url": ATLAS_MIDR,
            })
    if not MUNICIPIOS_PILOTO.issubset({item["municipio"] for item in registros}):
        raise ValueError("A importação precisa incluir os municípios do piloto.")
    return sorted(registros, key=lambda item: item["inicio"], reverse=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    rows = importar(parser.parse_args().csv)
    target = DATA / "ocorrencias_midr.json"
    temporary = target.with_suffix(".tmp")
    temporary.write_text(json.dumps({"arquivo": ARQUIVO_MIDR, "ocorrencias": rows},
                                    ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(target)
    print(f"{len(rows)} registros municipais importados da base oficial.")
