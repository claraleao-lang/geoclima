"""Síntese estática elaborada com IA a partir das fontes indicadas por município."""

MACRODRENAGEM_SJC = "https://www.sjc.sp.gov.br/media/dz5jtgkn/manual_drenagem_sustentavel_final_17dez2024.pdf#page=52"
PMRR_SJC = "https://www.sjc.sp.gov.br/media/313808/atualizacao-do-plano-municipal-de-reducao-de-riscos.pdf"
DECRETO_SJC = "https://servicos.sjc.sp.gov.br/Legislacao/compilada/32210"
DECRETO_CRISTINA = "https://www.almg.gov.br/atividade-parlamentar/leis/legislacao-mineira/lei/texto/print.html?ano=2026&num=74&tipo=DNE"
DECRETO_CRISTINA_NOV = "https://www.cristina.mg.gov.br/docs/legislacao/DL_2075_2026.pdf"
BACIA_CRISTINA = "https://comites.igam.mg.gov.br/w/bacia-hidrografica-do-rio-verde-gd4-"
RIO_CRISTINA = "https://sistemas.meioambiente.mg.gov.br/licenciamento/uploads/uXoNrnBGthMj6GtRfroBdCu2TYMPYy7r.pdf#page=2"
DIVISAS_CRISTINA = "https://www.almg.gov.br/legislacao-mineira/texto/LEI/2764/1962/?cons=1"

ANALYSES = {
    "3549904": {
        "courses": "Rios Paraíba do Sul, Buquira, Jaguari, Pararangaba e Comprido. "
                   "Córregos Vidoca, Cambuí, Lavapés e Senhorinha.",
        "courses_source": ("Manual de Drenagem Sustentável · Prefeitura", MACRODRENAGEM_SJC),
        "findings": [
            ("Várzeas e cheias dos rios", "O Paraíba do Sul recebe água de várias sub-bacias. "
             "Quando a vazão aumenta, a água pode avançar sobre as áreas baixas ao longo do rio "
             "e de seus afluentes. A camada do SGB ajuda a localizar terrenos suscetíveis a esse processo. "
             f"[Manual municipal]({MACRODRENAGEM_SJC})"),
            ("Escoamento e drenagem urbana", "O relatório do IPT modelou manchas de inundação em quatro "
             "sub-bacias e apontou a expansão urbana e a impermeabilização como fatores que alteram a "
             "infiltração. Entre os exemplos estudados estão Buquirinha, na bacia do Buquira, e "
             "Chácaras Araújo e Águas da Prata, na bacia do Pararangaba. A modelagem estima áreas "
             f"inundáveis sob cenários de chuva. [Relatório do PMRR, 2025]({PMRR_SJC}) · "
             f"[Decreto de aprovação, março de 2026]({DECRETO_SJC})"),
        ],
        "limit": "A suscetibilidade descreve o terreno. Para atribuir um episódio a transbordamento, "
                 "drenagem urbana ou à combinação dos dois, é preciso cruzar chuva, nível dos rios e registros "
                 "de campo no mesmo local e horário.",
    },
    "3120508": {
        "courses": "Rio Lambari e ribeirões Bananal e Água Limpa. O município integra a bacia do Rio Verde.",
        "courses_source": ("Divisão administrativa de Minas Gerais · ALMG", DIVISAS_CRISTINA),
        "findings": [
            ("O que ocorreu em 24 de novembro", "O decreto municipal registra que a chuva intensa elevou "
             "o Rio Lambari acima da calha natural e que, em alguns pontos, a capacidade de drenagem pluvial "
             "foi insuficiente. O documento associa esses fatores às inundações, enxurradas e alagamentos "
             f"em localidades urbanas e rurais. [Decreto municipal de 26/11/2026]({DECRETO_CRISTINA_NOV})"),
            ("Como os mecanismos se somam", "O transbordamento explica a inundação ao longo do rio. "
             "Em outros pontos, o escoamento da chuva pode acumular quando excede a capacidade da rede pluvial. "
             "O Lambari passa pelo município, que integra a bacia do Rio Verde. "
             f"[Rio Lambari · Semad]({RIO_CRISTINA}) · [Bacia do Rio Verde · IGAM]({BACIA_CRISTINA})"),
        ],
        "limit": "A consulta local do Cemaden não retornou medições para o painel. As fontes usadas aqui "
                 "não quantificam a chuva local nem permitem atribuir a cada ponto atingido uma causa específica.",
    },
}
