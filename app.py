"""Site local do Fitness Dashboard."""

import os
import re
import socket
import subprocess
import sys
import threading
import webbrowser
from datetime import date, timedelta
from pathlib import Path

from flask import Flask, abort, current_app, flash, g, redirect, render_template, request, url_for

import banco
import regras
from regras import FAIXAS, METRICAS

PORTA = 5000
DATA_MINIMA = date(2000, 1, 1)
DIAS_SEMANA = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
         "agosto", "setembro", "outubro", "novembro", "dezembro"]
VISOES = {"dia": "Diário", "semana": "Semanal", "mes": "Mensal", "ano": "Anual"}
TOPOS = (10, 50, 100)
FILTROS_RANKING = {"mes": "Mês", "ano": "Ano", "total": "Total"}


# ---------- formatação e leitura de valores ----------

def fmt_num(valor, casas=0):
    if valor is None:
        return "–"
    return f"{valor:,.{casas}f}".translate(str.maketrans(",.", ".,"))


def fmt_data(d):
    if isinstance(d, str):
        d = date.fromisoformat(d)
    return d.strftime("%d/%m/%Y")


def ler_data(texto):
    """Converte uma data ISO; retorna None se inválida, futura ou antiga demais."""
    try:
        d = date.fromisoformat(texto or "")
    except ValueError:
        return None
    return d if DATA_MINIMA <= d <= date.today() else None


def ler_inteiro(texto, nome, maximo, minimo=0):
    """Aceita 15000 ou 15.000. Vazio retorna None."""
    texto = (texto or "").strip()
    if not texto:
        return None
    if re.fullmatch(r"[0-9]{1,3}(\.[0-9]{3})+", texto):
        texto = texto.replace(".", "")
    if not re.fullmatch(r"[0-9]{1,9}", texto) or not minimo <= int(texto) <= maximo:
        raise ValueError(f"{nome}: informe um número inteiro entre {fmt_num(minimo)} e {fmt_num(maximo)}.")
    return int(texto)


# ---------- aplicação ----------

def con():
    if "con" not in g:
        g.con = banco.conectar(current_app.config["BANCO"])
    return g.con


def resumir_periodos(visao, limites, registros):
    """Média diária de cada métrica por semana, mês ou ano, com os dados dos gráficos."""
    periodos = []
    for ini, fim in limites:
        nome, rotulo = {
            "semana": (f"{fmt_data(ini)} a {fmt_data(fim)}", f"{ini:%d/%m}"),
            "mes": (f"{MESES[ini.month - 1]} de {ini.year}", f"{MESES[ini.month - 1][:3]}/{ini:%y}"),
            "ano": (str(ini.year), str(ini.year)),
        }[visao]
        dias = [r for d, r in registros.items() if ini <= d <= fim]
        periodos.append({
            "ini": ini,
            "nome": nome,
            "rotulo": rotulo,
            "dias": len(dias),
            "completos": sum(regras.meta_completa(r) for r in dias),
            "medias": {c: regras.media([r[c] for r in dias if c in r]) for c in METRICAS},
        })
    graficos = [
        {
            "chave": m.chave,
            "nome": m.nome,
            "unidade": m.unidade,
            "meta": m.meta,
            "rotulos": [p["rotulo"] for p in periodos],
            "datas": [p["nome"] for p in periodos],
            "valores": [p["medias"][m.chave] for p in periodos],
            "faixas": [regras.faixa(m.chave, p["medias"][m.chave]) for p in periodos],
        }
        for m in METRICAS.values()
    ]
    return periodos, graficos


def criar_app(caminho_banco=None):
    app = Flask(__name__)
    app.config["BANCO"] = str(
        caminho_banco or os.environ.get("FITNESS_DB") or Path(__file__).parent / "fitness.db"
    )
    app.config["TRUSTED_HOSTS"] = ["127.0.0.1", "localhost"]
    app.secret_key = os.urandom(32)
    banco.criar_tabelas(app.config["BANCO"])

    app.add_template_filter(fmt_num, "num")
    app.add_template_filter(fmt_data, "data")
    app.add_template_filter(lambda d: DIAS_SEMANA[d.weekday()], "dia_semana")
    app.context_processor(lambda: {"METRICAS": METRICAS, "FAIXAS": FAIXAS, "TOPOS": TOPOS, "faixa": regras.faixa})

    @app.teardown_appcontext
    def fechar(_erro):
        conexao = g.pop("con", None)
        if conexao is not None:
            conexao.close()

    @app.before_request
    def bloquear_outros_sites():
        # Impede que outra página aberta no navegador envie dados para cá.
        if request.method == "POST" and request.headers.get("Sec-Fetch-Site", "same-origin") != "same-origin":
            abort(403)

    @app.get("/")
    def acompanhamento():
        hoje = date.today()
        visao = request.args.get("visao", "dia")
        if visao not in VISOES:
            visao = "dia"
        ref = ler_data(request.args.get("data")) or hoje
        ini, fim = regras.periodo(visao, ref)
        registros = banco.dias(con(), ini, fim)
        datas = [ini + timedelta(days=i) for i in range((fim - ini).days + 1)]

        resumo = {}
        for chave in METRICAS:
            valores = [r[chave] for r in registros.values() if chave in r]
            resumo[chave] = {
                "total": sum(valores) if valores else None,
                "media": regras.media(valores),
                "metas": sum(regras.atingiu(chave, v) for v in valores),
            }

        graficos = [
            {
                "chave": m.chave,
                "nome": m.nome,
                "unidade": m.unidade,
                "meta": m.meta,
                "rotulos": [
                    f"{DIAS_SEMANA[d.weekday()]} {d:%d/%m}" if visao == "semana" else f"{d:%d}" for d in datas
                ],
                "datas": [fmt_data(d) for d in datas],
                "valores": [registros.get(d, {}).get(m.chave) for d in datas],
                "faixas": [regras.faixa(m.chave, registros.get(d, {}).get(m.chave)) for d in datas],
            }
            for m in METRICAS.values()
        ]
        periodos = []
        if visao == "ano":
            # São dias demais para um gráfico: o ano é mostrado pela média de cada mês.
            meses = [regras.periodo("mes", date(ini.year, mes, 1)) for mes in range(1, 13)]
            periodos, graficos = resumir_periodos("mes", meses, registros)
        titulo = {
            "dia": f"{DIAS_SEMANA[ini.weekday()]}, {fmt_data(ini)}",
            "semana": f"{fmt_data(ini)} a {fmt_data(fim)}",
            "mes": f"{MESES[ini.month - 1]} de {ini.year}",
            "ano": str(ini.year),
        }[visao]
        anterior = ini - timedelta(days=1)
        return render_template(
            "acompanhamento.html",
            visao=visao, visoes=VISOES, titulo=titulo, ref=ref, hoje=hoje, ini=ini, datas=datas,
            registros=registros, resumo=resumo, graficos=graficos, periodos=periodos,
            completos=sum(regras.meta_completa(r) for r in registros.values()),
            meta_completa=regras.meta_completa,
            anterior=anterior if anterior >= DATA_MINIMA else None,
            proximo=fim + timedelta(days=1) if fim < hoje else None,
        )

    @app.get("/medias")
    def medias():
        hoje = date.today()
        visao = request.args.get("visao")
        if visao not in ("mes", "ano"):
            visao = "semana"
        registros = banco.dias(con())
        quantidade = 12
        if visao == "ano":
            # Do primeiro ano com registro até o atual; no mínimo 2, para comparar com o anterior.
            primeiro = min(registros, default=hoje).year
            quantidade = min(12, max(2, hoje.year - primeiro + 1))
        limites = [regras.periodo(visao, hoje)]
        while len(limites) < quantidade:
            limites.insert(0, regras.periodo(visao, limites[0][0] - timedelta(days=1)))
        periodos, graficos = resumir_periodos(visao, limites, registros)
        return render_template("medias.html", visao=visao, periodos=periodos, graficos=graficos)

    @app.get("/ranking", defaults={"topo": 10})
    @app.get("/ranking/<int:topo>")
    def ranking(topo):
        if topo not in TOPOS:
            abort(404)
        hoje = date.today()
        filtro = request.args.get("filtro", "total")
        if filtro not in FILTROS_RANKING:
            filtro = "total"
        ref = ler_data(request.args.get("data")) or hoje
        ini, fim = (None, None) if filtro == "total" else regras.periodo(filtro, ref)
        titulo = {
            "mes": f"{MESES[ref.month - 1]} de {ref.year}", "ano": str(ref.year), "total": "todo o período",
        }[filtro]
        # Um mês nunca chega a 50 dias, então só a média do Top 10 faz sentido nele.
        topos = TOPOS[:1] if filtro == "mes" else TOPOS
        anterior = ini - timedelta(days=1) if ini else None
        rankings, medias_topo = {}, {}
        for chave in METRICAS:
            melhores = banco.melhores_dias(con(), chave, max(TOPOS), ini, fim)
            valores = [r["valor"] for r in melhores]
            rankings[chave] = melhores[:topo]
            medias_topo[chave] = [
                {"topo": n, "dias": len(valores[:n]), "media": regras.media(valores[:n])} for n in topos
            ]
        return render_template(
            "ranking.html",
            rankings=rankings, medias_topo=medias_topo, filtro=filtro, filtros=FILTROS_RANKING,
            titulo=titulo, ref=ref, topo=topo,
            anterior=anterior if anterior and anterior >= DATA_MINIMA else None,
            proximo=fim + timedelta(days=1) if fim and fim < hoje else None,
        )

    @app.get("/sequencia")
    def sequencia():
        hoje = date.today()
        registros = banco.dias(con())
        testes = {"completa": regras.meta_completa}
        for chave in METRICAS:
            testes[chave] = lambda r, chave=chave: regras.atingiu(chave, r.get(chave))
        nomes = {"completa": "Meta completa"} | {k: m.nome for k, m in METRICAS.items()}
        ultimos = [hoje - timedelta(days=i) for i in range(13, -1, -1)]
        linhas = []
        for chave, teste in testes.items():
            ok = {d for d, r in registros.items() if teste(r)}
            linhas.append({
                "chave": chave,
                "nome": nomes[chave],
                "dias": [
                    "ok" if d in ok else "andamento" if d == hoje
                    else "abaixo" if (registros.get(d) if chave == "completa" else chave in registros.get(d, {}))
                    else "vazio"
                    for d in ultimos
                ],
                **regras.sequencias(ok, hoje),
            })
        return render_template("sequencia.html", linhas=linhas, ultimos=ultimos, hoje=hoje)

    def pagina_registro(dia, form_dia=None, erro=None):
        if form_dia is None:
            form_dia = banco.dias(con(), dia, dia).get(dia, {})
        html = render_template("registro.html", dia=dia, hoje=date.today(), form_dia=form_dia, erro=erro)
        return html, 400 if erro else 200

    @app.get("/registro")
    def registro():
        dia = ler_data(request.args.get("data"))
        if dia is None:
            if request.args.get("data"):
                flash("Data inválida ou futura. Mostrando o dia de hoje.")
            dia = date.today()
        return pagina_registro(dia)

    @app.post("/registro/dia")
    def salvar_dia():
        dia = ler_data(request.form.get("data")) or abort(400)
        try:
            valores = {
                m.chave: ler_inteiro(request.form.get(m.chave), m.nome, m.maximo) for m in METRICAS.values()
            }
        except ValueError as e:
            return pagina_registro(dia, form_dia=request.form, erro=str(e))
        banco.salvar_dia(con(), dia, valores)
        flash(f"Dados de {fmt_data(dia)} salvos.")
        return redirect(url_for("registro", data=dia))

    return app


def abrir_navegador(url):
    """Abre no Google Chrome; se ele não estiver instalado, usa o navegador padrão."""
    for pasta in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
        chrome = Path(os.environ.get(pasta, "")) / "Google/Chrome/Application/chrome.exe"
        if chrome.is_file():
            subprocess.Popen([str(chrome), url])
            return
    webbrowser.open(url)


def porta_em_uso():
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", PORTA)) == 0


if __name__ == "__main__":
    # No Windows, duas cópias podem dividir a porta, e a mais antiga continua respondendo.
    if porta_em_uso():
        sys.exit("O site já está aberto em outra janela preta. Feche todas elas e abra o iniciar.bat de novo.")
    if "--sem-navegador" not in sys.argv:
        threading.Timer(1, abrir_navegador, [f"http://127.0.0.1:{PORTA}"]).start()
    criar_app().run(host="127.0.0.1", port=PORTA)
