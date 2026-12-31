"""Acesso ao banco SQLite."""

import sqlite3
from datetime import date

ESQUEMA = """
CREATE TABLE IF NOT EXISTS medicoes (
    data    TEXT NOT NULL,
    metrica TEXT NOT NULL CHECK (metrica IN ('passos', 'calorias', 'tempo')),
    valor   INTEGER NOT NULL CHECK (valor >= 0),
    origem  TEXT NOT NULL DEFAULT 'manual' CHECK (origem IN ('manual', 'samsung')),
    PRIMARY KEY (data, metrica)
);
"""


def conectar(caminho):
    con = sqlite3.connect(caminho, timeout=10)
    con.row_factory = sqlite3.Row
    return con


def criar_tabelas(caminho):
    con = conectar(caminho)
    try:
        con.executescript(ESQUEMA)
    finally:
        con.close()


def limites_iso(ini, fim):
    """Limites para BETWEEN; None deixa o lado aberto."""
    return ini.isoformat() if ini else "", fim.isoformat() if fim else "9999-12-31"


def dias(con, ini=None, fim=None):
    """Retorna {data: {métrica: valor}} apenas para dias com registro."""
    resultado = {}
    consulta = "SELECT data, metrica, valor FROM medicoes WHERE data BETWEEN ? AND ?"
    for r in con.execute(consulta, limites_iso(ini, fim)):
        resultado.setdefault(date.fromisoformat(r["data"]), {})[r["metrica"]] = r["valor"]
    return resultado


def salvar_dia(con, dia, valores):
    """Salva os valores digitados. None remove o valor (fica sem registro)."""
    with con:
        for metrica, valor in valores.items():
            if valor is None:
                con.execute(
                    "DELETE FROM medicoes WHERE data = ? AND metrica = ?",
                    (dia.isoformat(), metrica),
                )
            else:
                # Valor não alterado mantém a origem que já tinha.
                con.execute(
                    """INSERT INTO medicoes (data, metrica, valor, origem)
                       VALUES (?, ?, ?, 'manual')
                       ON CONFLICT (data, metrica) DO UPDATE
                       SET valor = excluded.valor, origem = 'manual'
                       WHERE valor <> excluded.valor""",
                    (dia.isoformat(), metrica, valor),
                )


def melhores_dias(con, metrica, limite, ini=None, fim=None):
    return con.execute(
        """SELECT data, valor FROM medicoes WHERE metrica = ? AND valor > 0 AND data BETWEEN ? AND ?
           ORDER BY valor DESC, data ASC LIMIT ?""",
        (metrica, *limites_iso(ini, fim), limite),
    ).fetchall()
