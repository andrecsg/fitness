import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

import banco
import regras
from app import criar_app

HOJE = date.today()


@pytest.fixture
def caminho(tmp_path):
    return tmp_path / "teste.db"


@pytest.fixture
def cliente(caminho):
    return criar_app(caminho).test_client()


@pytest.fixture
def con(cliente, caminho):
    c = banco.conectar(caminho)
    yield c
    c.close()


@pytest.mark.parametrize("chave,ouro,azul,verde", [
    ("passos", 15000, 10000, 5000), ("calorias", 1000, 500, 300), ("tempo", 200, 100, 50),
])
def test_limites_das_faixas(chave, ouro, azul, verde):
    esperado = {ouro: "ouro", ouro - 1: "azul", azul: "azul", azul - 1: "verde",
                verde: "verde", verde - 1: "amarelo", 0: "amarelo", None: None}
    assert {v: regras.faixa(chave, v) for v in esperado} == esperado


def test_meta_completa_exige_azul_nas_tres():
    assert regras.meta_completa({"passos": 10000, "calorias": 500, "tempo": 100})
    assert not regras.meta_completa({"passos": 30000, "calorias": 499, "tempo": 300})
    assert not regras.meta_completa({"passos": 30000, "calorias": 2000})


def test_sequencias():
    hoje = date(2026, 3, 10)
    dia = lambda n: hoje - timedelta(days=n)
    # Ontem encerra a sequência atual e hoje ainda está em andamento.
    s = regras.sequencias([dia(1), dia(2), dia(5), dia(6), dia(7)], hoje)
    assert s["atual"] == (2, dia(2), dia(1))
    assert s["recorde"] == (3, dia(7), dia(5))
    assert regras.sequencias([dia(0), dia(1)], hoje)["atual"][0] == 2
    assert regras.sequencias([dia(2)], hoje)["atual"][0] == 0
    assert regras.sequencias([], hoje)["recorde"][0] == 0


def test_periodos():
    assert regras.periodo("semana", date(2026, 12, 31)) == (date(2026, 12, 28), date(2027, 1, 3))
    assert regras.periodo("mes", date(2028, 2, 10)) == (date(2028, 2, 1), date(2028, 2, 29))


def test_top10_ordena_e_desempata_pela_data_mais_antiga(con):
    for i in range(12):
        banco.salvar_dia(con, date(2026, 1, i + 1), {"passos": 1000 * min(i, 10)})
    r = banco.top10(con, "passos")
    assert len(r) == 10
    assert [(x["valor"], x["data"]) for x in r[:2]] == [(10000, "2026-01-11"), (10000, "2026-01-12")]


def test_salvar_dia_e_apagar_valor(cliente, con):
    r = cliente.post("/registro/dia", data={"data": HOJE, "passos": "15.000", "calorias": "0", "tempo": ""})
    assert r.status_code == 302
    assert banco.dias(con) == {HOJE: {"passos": 15000, "calorias": 0}}
    cliente.post("/registro/dia", data={"data": HOJE, "passos": "", "calorias": "", "tempo": ""})
    assert banco.dias(con) == {}


@pytest.mark.parametrize("valor", ["-1", "abc", "1,5", "999999"])
def test_valor_invalido_nao_salva(cliente, con, valor):
    r = cliente.post("/registro/dia", data={"data": HOJE, "passos": valor})
    assert r.status_code == 400
    assert valor in r.text
    assert banco.dias(con) == {}


def test_data_futura_e_outro_site_sao_recusados(cliente, con):
    futuro = HOJE + timedelta(days=1)
    assert cliente.post("/registro/dia", data={"data": futuro, "passos": "1"}).status_code == 400
    r = cliente.post("/registro/dia", data={"data": HOJE, "passos": "1"}, headers={"Sec-Fetch-Site": "cross-site"})
    assert r.status_code == 403
    assert banco.dias(con) == {}


def test_media_ignora_dias_sem_registro(cliente, con):
    assert regras.media([]) is None
    assert regras.media([1, 2]) == 2
    ini, _ = regras.periodo("mes", HOJE)
    anterior = ini - timedelta(days=1)
    banco.salvar_dia(con, anterior, {"passos": 12000, "tempo": 60})
    banco.salvar_dia(con, anterior - timedelta(days=5), {"passos": 6001})
    pagina = cliente.get("/medias?visao=mes").text
    assert "Mês anterior: 9.001 passos" in pagina
    assert "Mês anterior: 60 min" in pagina


def test_banco_antigo_mantem_atividades(tmp_path):
    caminho = tmp_path / "antigo.db"
    c = banco.conectar(caminho)
    c.execute("CREATE TABLE atividades (id INTEGER PRIMARY KEY, tipo TEXT)")
    c.execute("INSERT INTO atividades (tipo) VALUES ('Corrida')")
    c.commit()
    criar_app(caminho)
    assert c.execute("SELECT count(*) FROM atividades").fetchone()[0] == 1
    c.close()


@pytest.mark.parametrize("com_dados", [False, True])
def test_todas_as_paginas_abrem(cliente, con, com_dados):
    if com_dados:
        banco.salvar_dia(con, HOJE, {"passos": 12345, "calorias": 600, "tempo": 120})
        banco.salvar_dia(con, HOJE - timedelta(days=1), {"passos": 100})
    for url in ["/", "/?visao=semana", "/?visao=mes", "/?visao=x&data=y", "/?data=2000-01-01",
                "/medias", "/medias?visao=mes", "/ranking", "/sequencia", "/registro"]:
        assert cliente.get(url).status_code == 200, url
    if com_dados:
        assert "12.345" in cliente.get("/").text
        assert "Meta completa:" in cliente.get("/").text
