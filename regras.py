"""Regras do dashboard: métricas, faixas, metas e sequências.

Este é o único lugar onde os valores das faixas são definidos.
"""

import math
from dataclasses import dataclass
from datetime import date, timedelta


@dataclass(frozen=True)
class Metrica:
    chave: str
    nome: str
    unidade: str
    ouro: int
    azul: int
    verde: int
    maximo: int  # limite de validação do valor diário

    @property
    def rotulo(self):
        return self.nome if self.nome.lower() == self.unidade else f"{self.nome} ({self.unidade})"

    @property
    def meta(self):
        """A meta diária é atingir no mínimo a faixa azul."""
        return self.azul


METRICAS = {
    m.chave: m
    for m in (
        Metrica("passos", "Passos", "passos", 15000, 10000, 5000, 200000),
        Metrica("calorias", "Calorias das atividades", "kcal", 1000, 500, 300, 20000),
        Metrica("tempo", "Tempo ativo", "min", 200, 100, 50, 1440),
    )
}

FAIXAS = {"ouro": "Ouro", "azul": "Azul", "verde": "Verde", "amarelo": "Amarelo"}


def faixa(chave, valor):
    """Retorna a faixa do valor, ou None quando não há registro."""
    if valor is None:
        return None
    m = METRICAS[chave]
    if valor >= m.ouro:
        return "ouro"
    if valor >= m.azul:
        return "azul"
    if valor >= m.verde:
        return "verde"
    return "amarelo"


def atingiu(chave, valor):
    return valor is not None and valor >= METRICAS[chave].meta


def meta_completa(dia):
    """dia: dicionário {métrica: valor}. Exige a meta nas 3 métricas."""
    return all(atingiu(chave, dia.get(chave)) for chave in METRICAS)


def media(valores):
    """Média arredondada dos valores registrados, ou None se não houver nenhum."""
    return math.floor(sum(valores) / len(valores) + 0.5) if valores else None


def sequencias(datas, hoje):
    """Calcula a sequência atual e o recorde a partir das datas com meta atingida.

    Cada resultado é (dias, início, fim). O dia de hoje ainda está em andamento,
    então a sequência que terminou ontem continua valendo.
    """
    blocos = []
    for d in sorted(set(datas)):
        if blocos and d - blocos[-1][1] == timedelta(days=1):
            blocos[-1][1] = d
        else:
            blocos.append([d, d])

    resultado = [((fim - ini).days + 1, ini, fim) for ini, fim in blocos]
    vazio = (0, None, None)
    recorde = max(resultado, key=lambda b: b[0], default=vazio)
    atual = vazio
    if resultado and resultado[-1][2] >= hoje - timedelta(days=1):
        atual = resultado[-1]
    return {"atual": atual, "recorde": recorde}


def periodo(visao, ref: date):
    """Primeiro e último dia da visão (dia, semana de segunda a domingo, mês ou ano)."""
    if visao == "semana":
        ini = ref - timedelta(days=ref.weekday())
        return ini, ini + timedelta(days=6)
    if visao == "mes":
        ini = ref.replace(day=1)
        proximo = (ini + timedelta(days=32)).replace(day=1)
        return ini, proximo - timedelta(days=1)
    if visao == "ano":
        return date(ref.year, 1, 1), date(ref.year, 12, 31)
    return ref, ref
