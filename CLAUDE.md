# Fitness Dashboard

Site web local, de uso pessoal (um único usuário, sem login), para registrar e acompanhar passos, tempo ativo, calorias e metas diárias. O registro manual e todas as telas estão prontos; os dados são digitados manualmente.

## Stack

- **Backend:** Python 3.15 + Flask, com páginas em Jinja2.
- **Banco:** SQLite no arquivo local `fitness.db`, acessado pelo módulo padrão `sqlite3`, sem ORM.
- **Frontend:** HTML, CSS e JavaScript puro, sem etapa de build. Gráficos com Chart.js, salvo em `static/` para funcionar sem internet.
- **Testes:** pytest.
- O servidor escuta apenas em `127.0.0.1`.

Mantenha simples: não acrescente frameworks ou dependências sem necessidade clara.

## Métricas e faixas

Valores totais por dia:

| Faixa | Passos | Calorias das atividades (kcal) | Tempo ativo (min) |
|---|---|---|---|
| Ouro | >= 15.000 | >= 1.000 | >= 200 |
| Azul | 10.000 a 14.999 | 500 a 999 | 100 a 199 |
| Verde | 5.000 a 9.999 | 300 a 499 | 50 a 99 |
| Amarelo | < 5.000 | < 300 | < 50 |

- O limite exato pertence à faixa superior (15.000 passos = ouro).
- Calorias são as gastas em atividade, não o gasto total do dia (que inclui o metabolismo basal).
- **Meta completa:** dia em que as 3 métricas (passos, calorias e tempo ativo) atingem a meta. A meta de cada métrica é no mínimo a faixa azul: 10.000 passos, 500 kcal e 100 minutos.
- Defina faixas e metas em um único lugar do código; nunca repita esses números em templates ou JavaScript.
- Cada métrica tem um ícone em `templates/_icone.html` (tênis em movimento, chama e cronômetro), usado ao lado do nome nos dashboards.
- Mostre o nome da faixa junto com a cor, sem depender só da cor.

## Telas

1. **Acompanhamento:** visões diária, semanal, mensal e anual. A diária mostra valor, faixa e quanto falta para a meta de cada métrica. A semanal e a mensal mostram a evolução por dia, totais, médias e número de dias com meta completa. A anual mostra a média diária de cada mês.
2. **Médias:** média diária de cada métrica por semana (últimas 12), por mês (últimos 12) ou por ano (do primeiro ano com registro até o atual, no máximo 12), com comparação entre o período atual e o anterior.
3. **Rankings Top 10, Top 50 e Top 100:** três páginas com o mesmo template (`/ranking`, `/ranking/50`, `/ranking/100`), com os melhores dias de cada métrica (passos, calorias, tempo ativo), com posição, valor e data. Em caso de empate, a data mais antiga vem primeiro. Abaixo, a média dos 10, 50 e 100 melhores dias; se houver menos dias registrados, usa os existentes e avisa quantos são. Filtros Mês, Ano e Total (padrão), com navegação entre períodos; no filtro Mês só aparece a média do Top 10, pois um mês não chega a 50 dias.
4. **Sequência:** dias consecutivos com a meta atingida, para cada métrica e para a meta completa. Mostra a sequência atual e o recorde, com as datas de início e fim.
5. **Registro:** inserir, editar e excluir os totais do dia. Ordem dos campos pedida pelo usuário: passos, tempo ativo, calorias.

Regras de cálculo:

- A semana começa na segunda-feira.
- Médias consideram apenas dias com registro.
- O dia atual, ainda incompleto, não quebra a sequência; um dia passado sem registro ou abaixo da meta quebra.

## Dados

- **Resumo diário** (tabela `medicoes`): uma linha por data e métrica, com valor e origem. É a fonte das faixas, do ranking e das sequências.
- **Atividades:** o registro de atividades individuais foi removido do site a pedido do usuário. A tabela `atividades` pode existir em `fitness.db` com registros antigos: não a apague sem autorização.
- Guarde a origem de cada valor (`manual` ou `samsung`). Reimportar não pode duplicar registros nem sobrescrever valores digitados manualmente.

### Relógio Samsung

- O Samsung Health não oferece uma API web para ler esses dados direto no site. O caminho planejado é exportar os dados pessoais no app do celular e importar os arquivos CSV pela tela de registro.
- Não presuma nomes de arquivos, colunas, unidades ou fuso horário: analise uma exportação real do usuário antes de escrever o importador.
- Importação adiada por decisão do usuário (31/12/2026), que prefere digitar os dados. Não implementar nem sugerir até que ele peça.

## Ambiente

- Windows 11 com PowerShell. Não use sintaxe exclusiva de bash em comandos e scripts.
- O caminho do projeto contém espaço (`Fitness Dashboard`): use sempre aspas.
- A pasta é sincronizada pelo OneDrive, que pode bloquear arquivos ou gerar cópias em conflito do banco. Mantenha conexões curtas, não use o modo WAL e preserve a variável de ambiente `FITNESS_DB`, que permite mudar o caminho do banco.
- Repositório **público**: https://github.com/andrecsg/fitness (branch `main`). Antes de cada commit, confira que não há dados pessoais nem o banco entre os arquivos.

## Convenções

- Interface em português brasileiro: datas em `dd/mm/aaaa`, ponto de milhar, vírgula decimal, unidades métricas.
- No banco, datas em ISO 8601 e números sem formatação; formate só na exibição.
- Mostre a unidade e o período em todo gráfico e indicador.
- "Sem registro" é diferente de zero: em `medicoes`, valor ausente é linha ausente (não gravar 0).
- Use consultas SQL parametrizadas e valide no servidor (sem valores negativos nem datas futuras).
- Testes devem cobrir os limites das faixas, sequências, ranking e reimportação, sempre com banco temporário, nunca com `fitness.db`.

## Privacidade e segurança dos dados

- Dados de saúde são pessoais: não os envie a serviços externos sem autorização explícita.
- Nunca apague nem recrie `fitness.db`. Antes de alterar o esquema, faça uma cópia de segurança.
- O `.gitignore` exclui o banco, as cópias de segurança e as exportações do relógio; mantenha assim.

## Comandos

O ambiente virtual fica fora do OneDrive, em `%LOCALAPPDATA%\fitness-dashboard\venv`.

```powershell
.\iniciar.bat                      # prepara o ambiente se preciso, inicia e abre http://127.0.0.1:5000 no Chrome
.\iniciar.bat --sem-navegador      # inicia sem abrir o navegador
& "$env:LOCALAPPDATA\fitness-dashboard\venv\Scripts\python.exe" -m pytest
```

## Estrutura

- `regras.py`: faixas, metas, sequências e períodos (sem acesso a banco)
- `banco.py`: esquema e consultas SQL
- `app.py`: rotas, validação e formatação
- `templates/`, `static/`: páginas, estilo e gráficos; as cores das faixas ficam em `static/style.css`
- `tests/`: testes
