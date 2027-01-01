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
    r = banco.melhores_dias(con, "passos", 10)
    assert len(r) == 10
    assert [(x["valor"], x["data"]) for x in r[:2]] == [(10000, "2026-01-11"), (10000, "2026-01-12")]


def test_medias_dos_melhores_dias(cliente, con):
    for i in range(60):
        banco.salvar_dia(con, date(2026, 1, 1) + timedelta(days=i), {"passos": 1000 * (i + 1)})
    pagina = cliente.get("/ranking").text
    assert "<b>55.500</b>" in pagina  # 10 melhores: 51 a 60 mil
    assert "<b>35.500</b>" in pagina  # 50 melhores: 11 a 60 mil
    assert "<b>30.500</b>" in pagina  # menos de 100 dias: média dos 60
    assert pagina.count("só 60 dias até agora") == 1


def test_filtro_do_ranking(cliente, con):
    banco.salvar_dia(con, date(2024, 12, 31), {"passos": 41000})
    banco.salvar_dia(con, date(2025, 1, 31), {"passos": 32000})
    banco.salvar_dia(con, date(2025, 2, 1), {"passos": 23000})
    banco.salvar_dia(con, date(2025, 2, 28), {"passos": 14000})
    banco.salvar_dia(con, date(2025, 3, 1), {"passos": 15500})

    def valores(url):
        pagina = cliente.get(url).text
        return [v for v in ("41.000", "32.000", "23.000", "15.500", "14.000") if f"<b>{v}</b>" in pagina]

    todos = ["41.000", "32.000", "23.000", "15.500", "14.000"]
    assert valores("/ranking") == valores("/ranking?filtro=total&data=2025-02-10") == todos
    assert valores("/ranking?filtro=x") == todos
    assert valores("/ranking?filtro=ano&data=2025-02-10") == todos[1:]
    assert valores("/ranking?filtro=mes&data=2025-02-10") == ["23.000", "14.000"]
    mes = cliente.get("/ranking?filtro=mes&data=2025-02-10").text
    assert "fevereiro de 2025" in mes and "<b>18.500</b>" in mes
    assert "<th>Top 50" not in mes
    assert "<th>Top 50" in cliente.get("/ranking?filtro=ano&data=2025-02-10").text
    assert "Sem registros neste período." in cliente.get("/ranking?filtro=mes&data=2023-05-01").text


def test_paginas_top_50_e_100(cliente, con):
    for i in range(110):
        banco.salvar_dia(con, date(2025, 1, 1) + timedelta(days=i), {"passos": 1000 + i})
    for topo, url in ((10, "/ranking"), (50, "/ranking/50"), (100, "/ranking/100")):
        pagina = cliente.get(url).text
        assert f"<h1>Top {topo}: todo o período</h1>" in pagina
        assert f"<td>{topo}º</td>" in pagina and f"<td>{topo + 1}º</td>" not in pagina
        assert pagina.count('aria-current="page"') == 1
        assert f'aria-current="page">Top {topo}</a>' in pagina
    # Os filtros e a navegação continuam na mesma página.
    pagina = cliente.get("/ranking/50?filtro=mes&data=2025-02-10").text
    assert "<td>28º</td>" in pagina and "<td>29º</td>" not in pagina
    assert "/ranking/50?filtro=ano&amp;data=2025-02-10" in pagina
    assert "/ranking/50?filtro=mes&amp;data=2025-01-31" in pagina
    assert cliente.get("/ranking/20").status_code == 404


def test_medalhas_nos_tres_primeiros(cliente, con):
    for i in range(5):
        banco.salvar_dia(con, date(2025, 1, 1) + timedelta(days=i), {"passos": 1000 + i})
    for url in ("/ranking", "/ranking/50", "/ranking/100"):
        pagina = cliente.get(url).text
        for posicao, medalha in enumerate("🥇🥈🥉", 1):
            assert pagina.count(medalha) == 1
            assert f'<td>{posicao}º<span class="medalha" aria-hidden="true">{medalha}</span></td>' in pagina
        assert "<td>4º</td>" in pagina


def test_visao_anual_mostra_media_por_mes(cliente, con):
    banco.salvar_dia(con, date(2025, 2, 1), {"passos": 12000, "calorias": 600, "tempo": 120})
    banco.salvar_dia(con, date(2025, 2, 28), {"passos": 7001})
    banco.salvar_dia(con, date(2024, 12, 31), {"passos": 90000})
    pagina = cliente.get("/?visao=ano&data=2025-06-15").text
    assert "<h1>2025</h1>" in pagina
    assert "19.001" in pagina and "9.501" in pagina
    assert "90.000" not in pagina


def test_ordem_dos_campos_no_registro(cliente):
    pagina = cliente.get("/registro").text
    posicoes = [pagina.index(f'name="{c}"') for c in ("passos", "tempo", "calorias")]
    assert posicoes == sorted(posicoes)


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


def test_medias_por_ano(cliente, con):
    # Sem registros antigos, mostra o ano atual e o anterior.
    assert cliente.get("/medias?visao=ano").text.count("/?visao=ano&amp;data=") == 2
    ano = HOJE.year
    banco.salvar_dia(con, date(ano, 1, 1), {"passos": 11111})
    banco.salvar_dia(con, date(ano - 1, 1, 1), {"passos": 12000, "tempo": 60})
    banco.salvar_dia(con, date(ano - 1, 12, 31), {"passos": 6001})
    banco.salvar_dia(con, date(ano - 3, 5, 1), {"passos": 7000})
    pagina = cliente.get("/medias?visao=ano").text
    assert "Média diária por ano" in pagina and "Este ano, até agora" in pagina
    assert "11.111 <small>passos por dia" in pagina
    assert "Ano anterior: 9.001 passos" in pagina
    assert "2.110 a mais" in pagina
    assert pagina.count("/?visao=ano&amp;data=") == 4  # inclui o ano sem registro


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
    for url in ["/", "/?visao=semana", "/?visao=mes", "/?visao=ano", "/?visao=x&data=y", "/?data=2000-01-01",
                "/medias", "/medias?visao=mes", "/medias?visao=ano", "/ranking", "/ranking?filtro=mes", "/ranking?filtro=ano",
                "/ranking?filtro=mes&data=2000-01-01", "/sequencia", "/registro"]:
        assert cliente.get(url).status_code == 200, url
    if com_dados:
        assert "12.345" in cliente.get("/").text
        assert "Meta completa:" in cliente.get("/").text
