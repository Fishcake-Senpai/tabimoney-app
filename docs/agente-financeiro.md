# Contrato com agentes de IA

Este documento é para quem conecta um agente de IA (Claude Desktop, Claude Code, Codex, Cursor, um script
agendado) ao aplicativo. O agente lê dados e grava correções, análises e recomendações por uma de duas portas,
que chamam as mesmas operações (`app/agente/operacoes.py`):

- **Servidor MCP `tabimoney`** (recomendado): `Tabimoney.exe mcp`, `financas mcp` ou `python -m app.mcp_server`,
  por stdio. Conecte em **Configurações › Conectar à IA**. Neste documento, cada comando tem uma ferramenta
  equivalente (tabela abaixo); os parâmetros têm os mesmos nomes, sem os hifens.
- **Linha de comando `financas`**: `financas.bat` na raiz, `.venv\Scripts\python.exe -m app.cli` ou
  `Tabimoney.exe cli`.

O agente nunca edita o SQLite diretamente. Toda resposta sai em JSON UTF-8, com valores em reais e percentuais e
pesos como fração (`0.153` = 15,3%).

Roteiros passo a passo, em `app/agente/roteiros/` (no MCP: ferramenta `roteiro`, prompts e resources
`tabimoney://roteiros/NOME`):

| Tarefa | Roteiro |
|---|---|
| Visão geral e escolha do roteiro | `visao-geral` |
| Ciclo completo: atualizar dados, analisar, recomendar e resumir | `ciclo` |
| Revisar gastos e recategorizar | `gastos` |
| Orçamento: metas de gastos e recomendações de economia | `orcamento` |
| Metas de alocação e onde aportar | `metas` |
| Análise completa de um ativo para o longo prazo (tese) | `analise-ativo` |
| Acompanhamento trimestral das teses (ações, FIIs, renda fixa) | `analise-trimestral` |
| Recomendações trimestrais e carteiras-modelo | `recomendacoes` |

Os modelos dos relatórios estão em `docs/agentes/modelo-relatorio-tese.md` (a tese de longo prazo, resource
`tabimoney://docs/modelo-relatorio-tese`) e `docs/agentes/modelo-relatorio-trimestral.md` (o acompanhamento,
resource `tabimoney://docs/modelo-relatorio-trimestral`). Os exemplos de JSON válidos estão em
`docs/agentes/exemplos/` (resources `tabimoney://exemplos/analise-ativo`, `analise-trimestral`, `recomendacoes` e
`orcamento`).

## Servidor MCP

**Ferramentas.** O tipo vira anotação MCP: *leitura* (`readOnlyHint`, o agente pode liberar de vez), *escrita
reversível*, **sensível** (`destructiveHint`; só com pedido explícito do usuário) e *longa*.

| Ferramenta | Tipo | Comando da CLI |
|---|---|---|
| `status` | leitura | — |
| `roteiro` | leitura | — |
| `tarefa_status` | leitura | — |
| `titulares` | leitura | `financas titulares` |
| `carteira_contexto` | leitura | `financas carteira contexto` |
| `carteira_posicoes` | leitura | `financas carteira posicoes` |
| `fundamentos_contexto` | leitura | `financas fundamentos contexto TICKER` |
| `fundamentos_atualizar` | longa (tarefa) | `financas fundamentos atualizar` |
| `metas_mostrar` | leitura | `financas metas mostrar` |
| `metas_definir` | **sensível** | `financas metas definir` |
| `metas_regiao` | escrita reversível | `financas metas regiao TICKER REGIAO` |
| `perfil_investidor` | leitura | `financas perfil mostrar` |
| `perfil_definir` | escrita reversível | `financas perfil definir HORIZONTE OBJETIVO` |
| `gastos_resumo` | leitura | `financas gastos resumo` |
| `gastos_listar` | leitura | `financas gastos listar` |
| `gastos_categorias` | leitura | `financas gastos categorias` |
| `gastos_regras` | leitura | `financas gastos regras` |
| `gastos_recategorizar` | escrita reversível | `financas gastos recategorizar` |
| `gastos_criar_regra` | escrita reversível | `financas gastos regra` |
| `gastos_remover_regra` | **sensível** | `financas gastos remover-regra ID` |
| `gastos_criar_categoria` | escrita reversível | `financas gastos criar-categoria` |
| `gastos_excluir_categoria` | **sensível** | `financas gastos excluir-categoria` |
| `gastos_restaurar_categoria` | escrita reversível | `financas gastos restaurar-categoria` |
| `gastos_criar_lancamento` | escrita reversível | `financas gastos criar-lancamento` |
| `gastos_editar_lancamento` | escrita reversível | `financas gastos editar-lancamento` |
| `gastos_ignorar` | escrita reversível | `financas gastos ignorar` |
| `gastos_ligar_reembolso` | escrita reversível | `financas gastos ligar-reembolso` |
| `gastos_desligar_reembolso` | escrita reversível | `financas gastos desligar-reembolso` |
| `gastos_exportar_csv` | escrita (grava um arquivo) | `financas gastos exportar-csv` |
| `importacao_desfazer` | **sensível** | `financas importacao desfazer ID` |
| `pendencia_dispensar` | escrita reversível | `financas pendencia dispensar TIPO CHAVE` |
| `proximos_dias` | leitura | `financas proximos-dias` |
| `contas_fixas_listar` | leitura | `financas contas-fixas listar` |
| `contas_fixas_salvar` | escrita reversível | `financas contas-fixas salvar` |
| `contas_fixas_remover` | **sensível** | `financas contas-fixas remover ID` |
| `relatorio_exportar` | escrita (grava um arquivo) | `financas relatorio exportar` |
| `orcamento_mostrar` | leitura | `financas orcamento mostrar` |
| `orcamento_contexto` | leitura | `financas orcamento contexto` |
| `orcamento_definir` | **sensível** | `financas orcamento definir` |
| `orcamento_remover` | **sensível** | `financas orcamento remover` |
| `orcamento_importar_recomendacoes` | escrita reversível | `financas orcamento importar-recomendacoes ARQUIVO` |
| `analise_importar` | escrita reversível | `financas analise importar ARQUIVO` |
| `analise_listar` | leitura | `financas analise listar` |
| `analise_mostrar` | leitura | `financas analise mostrar ID` |
| `recomendacoes_importar` | escrita reversível | `financas recomendacoes importar ARQUIVO` |
| `recomendacoes_listar` | leitura | `financas recomendacoes listar` |
| `recomendacoes_mostrar` | leitura | `financas recomendacoes mostrar` |
| `alertas_listar` | leitura | `financas alertas listar` |
| `alertas_resolver` | escrita reversível | `financas alertas resolver ID` |
| `backup` | escrita reversível | `financas backup` |
| `atualizar_dados` | longa (tarefa) | `financas atualizar` |
| `ir_contexto` | leitura | `financas ir contexto` |
| `ir_acoes` | leitura | `financas ir acoes` |
| `ir_estimativa` | leitura | `financas ir estimativa` |
| `ir_declaracao` | leitura | `financas ir declaracao` |
| `ir_fonte_salvar` | escrita reversível | `financas ir fonte` |
| `ir_dependente_salvar` | escrita reversível | `financas ir dependente` |
| `ir_previdencia_oficial` | escrita reversível | `financas ir previdencia-oficial` |
| `ir_deducao_marcar` | escrita reversível | `financas ir deducao` |
| `ir_deducao_adicionar` | escrita reversível | `financas ir deducao-manual` |
| `ir_pendencia_resolver` | escrita reversível | `financas ir pendencia TIPO` |
| `previdencia_aporte_registrar` | escrita reversível | `financas previdencia aporte PLANO DATA VALOR` |
| `patrimonio_contexto` | leitura | `financas patrimonio contexto` |
| `patrimonio_salvar` | escrita reversível | `financas patrimonio salvar` |
| `patrimonio_remover` | **sensível** | `financas patrimonio remover ID` |
| `patrimonio_simular_avaliacao` | leitura | `financas patrimonio simular ID` |
| `patrimonio_registrar_avaliacao` | escrita reversível | `financas patrimonio avaliar ID` |

**Diferenças em relação à CLI:**

- **Titular:** o parâmetro `titular` (nome) no lugar de `--titular`, nas ferramentas de carteira, metas e gastos.
- **Importações:** `analise_importar`, `recomendacoes_importar` e `orcamento_importar_recomendacoes` recebem o
  JSON direto como argumento (`relatorios` ou `conjunto`), sem arquivo. O esquema documenta cada campo; as regras
  e as mensagens de erro são as mesmas da CLI.
- **Paginação:** `gastos_listar` devolve 50 lançamentos por padrão (máximo 200) e `proximo_deslocamento` quando há
  mais; `campos` reduz cada lançamento aos campos pedidos (o `id` vem sempre). A CLI aceita `--deslocamento`.
- **Tarefas longas:** `atualizar_dados` e `fundamentos_atualizar` esperam até ~25 s. Se não terminarem, devolvem
  `tarefa_id`, `situacao: "rodando"` e `etapa`; acompanhe com `tarefa_status` até `concluida` (com `resultado`)
  ou `falhou` (com `erro`). Chamar de novo enquanto roda devolve a mesma tarefa.
- **Backup automático:** antes da primeira escrita de cada sessão, o servidor faz backup e devolve o caminho em
  `backup_automatico`.
- **Autor:** análises, regras, categorias, metas e recomendações gravadas pelo MCP levam como autor o nome do
  cliente (`clientInfo.name`, ex.: `claude-code`), não `agente`.
- **Erros:** voltam como erro da ferramenta, com a mesma mensagem da CLI (`{"erro": ...}` na CLI).
- **Demonstração:** `Tabimoney.exe mcp --demo` (entrada `tabimoney-demo`) serve a base de demonstração;
  `atualizar_dados` e `backup` são recusados.
- **Saída:** JSON compacto, numa linha.

**Prompts** (no Claude Code, `/mcp__tabimoney__NOME`): `ciclo`, `revisar_gastos`, `orcamento`, `onde_aportar`,
`analise_ativo`, `analise_trimestral`, `recomendacoes` e `imposto_renda`, cada um com o roteiro e os parâmetros do pedido.

## 0. Titulares (gestão a dois)

| Comando | Para quê |
|---|---|
| `financas titulares` | Titulares, conexões Pluggy (sem segredos) com o titular de cada Item ID, e as contas de cada um |
| `financas --titular Ana <grupo> <ação>` | Qualquer comando só com as contas daquele titular (nome ou id). Sem a opção, vale a casa toda |
| `financas --demo <grupo> <ação>` | O mesmo comando na demonstração (casal fictício Lucas e Marina, base separada). Para testar um roteiro sem tocar nos dados do usuário. `atualizar` e `backup` são recusados |

Com mais de um titular, as contas de quem não é o principal têm o sufixo `" · Nome"` no nome. `carteira contexto`
traz `titular` (`"casa"` ou o nome) e `titulares`; os lançamentos trazem `titular`. As metas de alocação podem ser
por titular (`metas.de` diz se valem as do titular ou as da casa). As metas de gastos (`orcamento`) são sempre da
casa e ignoram `--titular`. Ao recomendar, diga de quem é a análise.

## 1. Gastos e categorias

| Comando | Para quê |
|---|---|
| `financas gastos resumo [--meses 6]` | Gasto por categoria mês a mês, variação do último mês fechado contra a média dos 3 anteriores e os lançamentos que puxaram cada mudança |
| `financas gastos listar --mes 2026-08 [--categoria X] [--busca txt] [--conta Nubank] [--origem auto\|regra\|manual] [--so-gastos]` | Lançamentos com `id`, categoria efetiva e categoria automática |
| `financas gastos categorias` | Categorias existentes, o uso de cada uma e as excluídas; as internas (fora de receita e despesa) vêm à parte |
| `financas gastos criar-categoria "Delivery"` | Cria uma categoria; se já existe em qualquer grafia, devolve a existente com `criada: false` |
| `financas gastos excluir-categoria "Delivery" --destino Outros` | Exclui uma categoria própria. Em uso e sem `--destino`, é bloqueada (sai com código 2 e mostra o que depende dela). `--destino automatica` devolve os lançamentos à categoria automática. As padrão não podem ser excluídas |
| `financas gastos restaurar-categoria "Delivery"` | Desfaz a exclusão: o que ainda está no destino volta para a categoria |
| `financas gastos recategorizar --id 812 813 --categoria Alimentação` | Corrige lançamentos específicos (`--automatica` desfaz) |
| `financas gastos ligar-reembolso --reembolso 910 --compra 812` | Liga uma entrada à compra que ela devolve: pagou 200 e recebeu 150, o gasto conta como 50 no mês da compra, e a entrada sai das receitas. `gastos listar` passa a trazer `valor_apos_reembolso` nos dois. `desligar-reembolso` desfaz |
| `financas gastos regra --contem "PAGTO SALARIO" --categoria Salário [--conta ...] [--nota "..."]` | Regra permanente, que vale para lançamentos antigos e futuros |
| `financas gastos regras` / `financas gastos remover-regra ID` | Lista ou remove regras |

A categoria efetiva segue esta ordem: **manual** > **regra** (a de texto mais longo) > **automática**. Sincronizar
de novo não desfaz as correções. Categorias internas (`Investimentos`, `Pagamento de fatura`,
`Transferência própria`, `Transferência entre titulares`) não contam como receita nem como despesa.

## 2. Metas de alocação

| Comando | Para quê |
|---|---|
| `financas metas mostrar [--aporte 5000]` | Metas, balanço atual, desvios, avisos e para onde vai o aporte (sem aporte: média de sobra mensal) |
| `financas metas definir [--reserva 30000] [--renda-fixa 40] [--renda-variavel 60] [--internacional 30] [--previdencia sim\|nao]` | Grava metas. Só faça isso com pedido explícito do usuário |
| `financas metas regiao TICKER nacional\|internacional\|automatica` | Corrige a exposição de um ativo |

As regras do cálculo:

- A **reserva de emergência** é uma meta em reais, formada pelo caixa em conta menos a fatura em aberto.
  O caixa acima da meta conta como renda fixa.
- As metas de **renda fixa** e **renda variável** valem sobre o *investível* (tudo menos a reserva) e somam 100%.
  A previdência entra na renda fixa se `previdencia_conta_como_renda_fixa`.
- A meta **internacional** é a fatia da renda variável que fica no exterior: BDRs e ETFs de índice externo
  (IVVB11, NASD11, QBTC11…), com correção por ativo.
- O **plano de aporte** nunca vende: completa a reserva e depois reforça as classes abaixo da meta, na
  proporção do que falta. `aporte_para_equilibrar_sem_vender` é o valor mínimo para zerar os excessos.

Toda recomendação de carteira precisa respeitar essas metas ou dizer explicitamente por que propõe desviar delas.

## 2.1 Perfil do investidor

| Comando | Para quê |
|---|---|
| `financas perfil mostrar` | Horizonte e objetivo guardados, se estão vencidos e as opções válidas |
| `financas perfil definir HORIZONTE OBJETIVO` | Grava o que o **usuário** respondeu. Horizonte: `menos-de-5`, `5-10`, `10-20` ou `mais-de-20`. Objetivo: `renda`, `crescimento` ou `os-dois` |

- As análises de investimento são de longo prazo e começam pelo perfil. Sem perfil (`configurado: false`) ou com
  mais de 12 meses (`vencido: true`), o agente pergunta ao usuário antes de analisar; nunca inventa.
- Com `menos-de-5`, ações e FIIs não cabem no prazo: o agente não faz análise de compra e sugere revisar reserva e
  renda fixa.
- Vale por titular, como as metas: sem perfil próprio, o titular usa o da casa (`de`). `carteira contexto` traz o
  perfil em `perfil`. O usuário também vê e edita em **Investimentos › Metas**.

## 3. Carteira e fundamentos

| Comando | Para quê |
|---|---|
| `financas carteira contexto [--aporte X]` | **Ponto de partida do agente**: perfil do investidor, metas e balanço, posições com fundamentos, avisos e a última análise de cada ativo, renda fixa, previdência, caixa e a recomendação anterior |
| `financas carteira posicoes` | Versão curta, só com as posições |
| `financas fundamentos atualizar [TICKER ...]` | Baixa ITR/DFP da CVM (cache semanal) e recalcula os avisos por regras |
| `financas fundamentos contexto TICKER` | Tudo sobre uma empresa: perfil, indicadores, série trimestral, links da CVM, avisos e relatórios anteriores |
| `financas analise listar [--ticker X] [--tipo ativo\|renda_fixa\|previdencia\|carteira]` | Relatórios guardados (sem o corpo) |
| `financas analise mostrar ID` | Relatório completo, para comparar com o trimestre anterior |
| `financas alertas listar` / `financas alertas resolver ID` | Avisos |
| `financas relatorio exportar [--periodo mes\|trimestre\|ano] [--referencia AAAA-MM] [--arquivo X]` | Relatório do período num HTML que abre sozinho; mascara contas e nomes em Pix (`--sem-mascara` mostra) e traz o extrato (`--sem-extrato` tira) |
| `financas backup` | Cópia da base antes de mudanças em massa |
| `financas atualizar` | Backup + Open Finance + cotações/CDI + balanços da CVM, com o resultado de cada etapa |

As fontes dos dados:

- **CVM**: demonstrações oficiais (ITR/DFP). Em `quarters`, os fluxos (receita, EBIT, lucro, caixa operacional,
  capex, dividendos pagos) são do trimestre isolado; os saldos (ativo, patrimônio, caixa, dívida, ações) são na
  data. Os campos `*_ttm` somam 12 meses. A série trimestral cobre os últimos 3 anos.
- **CVM, série anual** (`anos` no `fundamentos contexto`): até 10 exercícios da DFP (31/12), com receita, lucro,
  margem, ROE, dívida líquida/EBITDA, proventos e payout em `serie`, e CAGR de 5 e 10 anos, ROE médio de 5 anos e
  anos com lucro ou prejuízo em `resumo`. Ano sem DFP guardada sai da soma dos 4 trimestres. Proventos por ação
  não são ajustados por desdobramento.
- **brapi (plano gratuito)**: preço, valor de mercado, setor e descrição. Se a brapi recusar o ativo, o valor de
  mercado sai da última cotação guardada × total de ações informado à CVM (setor e descrição ficam os anteriores).
- **Cotações diárias**: brapi; o Yahoo Finance é a reserva quando ela recusa e completa o histórico antigo.
- Bancos e seguradoras (`is_financial`) não têm EBIT, EBITDA nem dívida líquida.
- ETFs e FIIs não têm dados da CVM; analise-os pelo índice, pelos relatórios gerenciais e pelos proventos.

## 4. Relatórios de análise (`financas analise importar arquivo.json`)

Um objeto ou uma lista (exemplo em `docs/agentes/exemplos/analise-trimestral.json`):

```json
{
  "ticker": "EGIE3",
  "period": "2T26",
  "model": "claude-opus-5-5",
  "report": {
    "kind": "trimestral",
    "title": "EGIE3 2T26: qualidade alta, preço esticado",
    "summary": "Uma ou duas frases com a conclusão.",
    "body_md": "## Resumo\n...(modelo em docs/agentes/modelo-relatorio-trimestral.md)",
    "verdict": "cara",
    "score": 6.8,
    "fair_price": 38.40,
    "sources": ["https://www.rad.cvm.gov.br/...", "Release de resultados 2T26"]
  },
  "metrics": [{"metric": "roic", "value": 0.27, "period_end": "2026-06-30", "period_type": "TTM", "unit": "fração"}],
  "alerts": [{"code": "crescimento_parado", "severity": "atencao", "message": "Receita sem crescer há 4 trimestres.",
              "period_end": "2026-06-30"}]
}
```

- **Tipo (`kind`):** `tese` para a análise completa de longo prazo (roteiro `analise-ativo`, vale 12 meses) e
  `trimestral` (padrão) para o acompanhamento de cada balanço. A tese e o trimestral do mesmo período convivem.
- **Assunto:** use `ticker` para ação, FII, ETF ou BDR da carteira. Para renda fixa ou previdência, omita
  `ticker` e informe `"subject": "Tesouro IPCA+ 2029"` e `"subject_type": "renda_fixa"` (ou `"previdencia"`).
  Para a carteira toda, use `"subject_type": "carteira"`.
- **Histórico:** um relatório por assunto, período (`2T26`), tipo (`kind`) e autor. Reimportar a mesma
  combinação substitui a versão; os períodos anteriores ficam guardados no histórico, que a tela do ativo e
  `/analises` exibem.
- **Corpo (`body_md`):** Markdown com títulos (`##`), listas, checklists (`- [x]`), tabelas, citações e links
  `https://`. HTML é exibido como texto. Siga o modelo para que todos os relatórios tenham as mesmas seções.
- **Campos de leitura:** `verdict` aceita `barata`, `justa`, `cara` ou `null`; `score` vai de 0 a 10;
  `fair_price` vem em reais por ação/unit.
- **Métricas e avisos exigem ticker.** Métricas usam `snake_case` e `period_type` igual a `Q`, `TTM` ou
  `SNAPSHOT`; avisos usam `severity` igual a `critico`, `atencao`, `info` ou `positivo`, e o mesmo `code` +
  `period_end` atualiza em vez de duplicar.
- **Métricas do método de longo prazo** (`period_type` `SNAPSHOT`): `nota_qualidade` (sim − não no checklist),
  `checklist_sim`, `filtro_entrada` (1 passa, 0 reprova) e `margem_seguranca` (fração), além de `roe_medio_5a`,
  `cagr_receita_5a`, `cagr_lucro_5a`, `cagr_lucro_10a`, `cagr_proventos_5a` e `anos_com_lucro_10a`. `score` = 10 ×
  respostas sim ÷ perguntas.
- **Validação:** um item inválido recusa o lote inteiro, sem gravar metade.

## 5. Recomendações trimestrais (`financas recomendacoes importar arquivo.json`)

Um conjunto por trimestre (exemplo em `docs/agentes/exemplos/recomendacoes.json`):

```json
{
  "period": "3T26",
  "title": "3T26: menos commodities, mais internacional",
  "summary": "Conclusão em duas frases.",
  "body_md": "## Tese do trimestre\n...\n## Como isso encaixa nas metas\n...",
  "model": "claude-opus-5-5",
  "sources": ["..."],
  "changes": [
    {"action": "reduzir", "ticker": "CSNA3", "target_weight": 0.02, "conviction": 4, "rationale": "..."},
    {"action": "comprar", "ticker": "ITUB4", "name": "Itaú Unibanco", "asset_class": "Ação", "region": "nacional",
     "target_weight": 0.05, "conviction": 4, "fair_price": 45.0, "rationale": "..."}
  ],
  "portfolios": [
    {"name": "Dividendos com qualidade", "risk_profile": "moderado", "description": "...", "rationale_md": "...",
     "items": [{"ticker": "PSSA3", "target_weight": 0.3, "rationale": "..."}, {"ticker": "ALUP11", "target_weight": 0.7}]}
  ]
}
```

- `changes` são as mudanças na carteira atual. `action` aceita `comprar`, `aumentar`, `manter`, `reduzir`,
  `vender` ou `incluir`.
- `target_weight` é o peso dentro da **renda variável** (0.05 ou 5 = 5%).
- `conviction` vai de 1 a 5, e `fair_price` vem em reais.
- `portfolios` são carteiras-modelo de renda variável com o perfil do usuário. Os pesos de cada uma somam 100%.
  A tela mostra quanto o usuário já tem de cada carteira (sobreposição) e o que falta.
- Itens sem ticker (ex.: um título de renda fixa) usam `name`.
- Reimportar o mesmo `period` e autor substitui o conjunto; trimestres anteriores ficam no histórico.

## 6. Metas de gastos e recomendações orçamentárias

| Comando | Para quê |
|---|---|
| `financas orcamento mostrar` | Mês corrente contra cada meta: gasto, projeção, situação, quanto cabe por dia e histórico de 6 meses |
| `financas orcamento contexto [--meses 6]` | **Ponto de partida da análise**: orçamento, receitas e despesas por mês, gasto por categoria, o que mudou, metas sugeridas pela média e a recomendação anterior |
| `financas orcamento definir --nome X --categorias "A,B" --limite 1200 [--aviso 80]` / `--total` | Cria ou atualiza uma meta. Só com pedido explícito do usuário |
| `financas orcamento remover --nome X` | Remove uma meta. Só com pedido explícito do usuário |
| `financas orcamento importar-recomendacoes arquivo.json` | Grava as recomendações do mês (exemplo em `docs/agentes/exemplos/orcamento.json`) |

As regras de cálculo:

- **Gasto:** o mesmo da tela Gastos (saídas menos estornos, sem movimentos internos).
- **Categorias:** cada uma pertence a no máximo uma meta. A meta com `"*"` (`--total`) acompanha todos os gastos do mês.
- **Situação da meta:**
  - `estourou`: o gasto passou do limite;
  - `risco`: a projeção passa do limite;
  - `perto`: o gasto chegou ao % de aviso, mas a projeção cabe no limite;
  - `ok`: nenhum deles.
- **Projeção:** gasto fixo (conta fixa, parcela ou cobrança estável nos 3 meses anteriores) conta uma vez, o fixo que
  ainda não caiu entra pelo valor de sempre e só o gasto variável segue o ritmo até hoje. Antes do 5º dia, vale o maior
  entre o gasto (com o fixo esperado) e a média de 3 meses.

Formato de `importar-recomendacoes`:

```json
{
  "period": "2026-09",
  "title": "Setembro: Pix e alimentação fora puxam o orçamento",
  "summary": "Duas ou três frases com o diagnóstico.",
  "body_md": "## Diagnóstico\n...\n## O que mudar\n...",
  "expected_monthly_savings": 420.0,
  "model": "claude-opus-5-5",
  "items": [
    {"action": "ajustar", "budget": "Alimentação fora", "current_limit": 1350, "suggested_limit": 1200,
     "expected_monthly_savings": 150, "priority": 1, "rationale": "..."},
    {"action": "criar", "budget": "Assinaturas", "categories": ["Assinaturas"], "suggested_limit": 60, "priority": 3,
     "rationale": "..."},
    {"action": "economizar", "budget": "Pix e outros", "expected_monthly_savings": 270, "priority": 2, "rationale": "..."}
  ]
}
```

- `action` aceita `criar`, `ajustar`, `manter`, `remover` ou `economizar`. Os tipos que mudam metas (`criar`,
  `ajustar`, `remover`) ganham botão "Aplicar"; `economizar` é orientação sem mudar meta.
- Valores em reais. `suggested_limit` é obrigatório em `criar` e `ajustar`; `categories` é obrigatório em `criar`.
- Um conjunto por mês e autor: reimportar substitui. Um item inválido recusa o lote inteiro.

## 7. Imposto de renda

O IR é por pessoa: as ferramentas `ir_*` usam o `titular` informado ou, sem ele, o titular principal. Valores em
reais. Regras e fontes: `app/services/ir/parametros.py`; guia do usuário no repositório:
`docs/guia/imposto-de-renda.md`.

- **Parâmetros por ano** (`app/services/ir/parametros.py`): tabelas mensal e anual, redutor da Lei 15.270,
  desconto simplificado, dependente, educação, INSS, retenção de dividendos e IRPFM, cada ano com a fonte e o que
  falta confirmar. A partir de abril de um ano, se a declaração daquele ano ainda não foi conferida
  (`EXERCICIO_CONFIRMADO`), `ir_contexto` traz `aviso_regras` e o app mostra o aviso em Revisar até uma versão nova
  revisar os parâmetros.
- **Bolsa** (`ir_acoes`): preço médio por titular, juntando as corretoras; grupos comum (15%), day trade (20%) e
  FII/Fiagro (20%); isenção das ações e units com vendas de ações até R$ 20 mil no mês (day trade conta no limite);
  prejuízo compensado sem prazo; IRRF de 0,005% (acima de R$ 1) e 1% no day trade; DARF 6015 com mínimo de R$ 10.
  `pendencias` com `bloqueia: true` deixam o resultado sem conferência.
- **Estimativa** (`ir_estimativa`): `modelos.completo` e `modelos.simplificado` (deduções, base, imposto, redução,
  doações, devido), `melhor`, `saldo` (negativo = restituição), `previdencia` (limite de 12%, participante, empresa,
  `falta`, `economia_completar` contra o melhor modelo, `ajuda`), `dividendos` e `irpfm` (sem o redutor do art. 16-B).
- **Deduções:** categoria com tipo (`ir_deducao_marcar` com `categoria`) conta todos os lançamentos dela, exceto
  farmácia, academia, curso livre e material escolar; a marcação do lançamento manda na categoria (`nenhuma` tira).
  `beneficiario` é `titular` ou `dep:<id>` (ids de `perfil.dependentes`). O CPF/CNPJ do prestador fica só na base
  local.
- **Previdência:** só o aporte do `participante` em PGBL deduz; `empresa` e VGBL não.
- **Declaração** (`ir_declaracao`): `secoes` na ordem do programa da Receita, cada uma com `ficha` e `itens`
  (`campos` com `rotulo`, `valor` no formato do programa e `copiar`), e o `checklist` de documentos. Não há
  arquivo para importar no programa.
