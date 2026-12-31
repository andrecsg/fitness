"""Site local do Fitness Dashboard."""

import os
import re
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
VISOES = {"dia": "Diário", "semana": "Semanal", "mes": "Mensal"}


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
    app.context_processor(lambda: {"METRICAS": METRICAS, "FAIXAS": FAIXAS, "faixa": regras.faixa})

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
        titulo = {
            "dia": f"{DIAS_SEMANA[ini.weekday()]}, {fmt_data(ini)}",
            "semana": f"{fmt_data(ini)} a {fmt_data(fim)}",
            "mes": f"{MESES[ini.month - 1]} de {ini.year}",
        }[visao]
        anterior = ini - timedelta(days=1)
        return render_template(
            "acompanhamento.html",
            visao=visao, visoes=VISOES, titulo=titulo, ref=ref, hoje=hoje, ini=ini, datas=datas,
            registros=registros, resumo=resumo, graficos=graficos,
            completos=sum(regras.meta_completa(r) for r in registros.values()),
            meta_completa=regras.meta_completa,
            anterior=anterior if anterior >= DATA_MINIMA else None,
            proximo=fim + timedelta(days=1) if fim < hoje else None,
        )

    @app.get("/medias")
    def medias():
        visao = "mes" if request.args.get("visao") == "mes" else "semana"
        limites = [regras.periodo(visao, date.today())]
        while len(limites) < 12:
            limites.insert(0, regras.periodo(visao, limites[0][0] - timedelta(days=1)))
        registros = banco.dias(con(), limites[0][0], limites[-1][1])
        periodos = []
        for ini, fim in limites:
            dias = [r for d, r in registros.items() if ini <= d <= fim]
            periodos.append({
                "ini": ini,
                "nome": f"{fmt_data(ini)} a {fmt_data(fim)}" if visao == "semana"
                else f"{MESES[ini.month - 1]} de {ini.year}",
                "rotulo": f"{ini:%d/%m}" if visao == "semana" else f"{MESES[ini.month - 1][:3]}/{ini:%y}",
                "dias": len(dias),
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
        return render_template("medias.html", visao=visao, periodos=periodos, graficos=graficos)

    @app.get("/ranking")
    def ranking():
        return render_template(
            "ranking.html", rankings={chave: banco.top10(con(), chave) for chave in METRICAS}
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


if __name__ == "__main__":
    if "--sem-navegador" not in sys.argv:
        threading.Timer(1, webbrowser.open, [f"http://127.0.0.1:{PORTA}"]).start()
    criar_app().run(host="127.0.0.1", port=PORTA)
