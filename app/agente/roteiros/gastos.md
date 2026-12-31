---
titulo: Revisar gastos e recategorizar
descricao: Revisa os gastos, explica o que mudou por categoria e corrige categorias erradas vindas do Open Finance (lançamento a lançamento ou com regras permanentes).
---

# Revisar gastos e recategorizar

1. **Panorama:** chame `gastos_resumo`. Olhe `o_que_mudou`, que traz o último mês fechado contra a média dos 3
   anteriores, com os lançamentos que puxaram a mudança.
2. **Procure erros:** chame `gastos_listar` com `mes` e `so_gastos: true`, depois com `categoria: "Outros"` e
   `categoria: "Pix e transferências"`. A lista vem paginada: se houver `proximo_deslocamento`, repita com
   `deslocamento` igual a ele. Use `campos` (ex.: `["data", "descricao", "valor", "categoria"]`) para respostas
   menores. Os erros típicos são:
   - salário ou reembolso da empresa como despesa ou em categoria de consumo;
   - compra ou venda de ações, CDB ou previdência classificada como "Compras" (o certo é `Investimentos`);
   - PIX para a própria pessoa como gasto (o certo é `Transferência própria`);
   - PIX entre titulares da casa (veja `titulares`) como gasto (o certo é `Transferência entre titulares`);
   - estabelecimento classificado errado pela Pluggy (ex.: "Google One" como Lazer).
3. **Corrija:**
   - erro que se repete (mesmo estabelecimento ou pagador): `gastos_criar_regra` com `contem`, `categoria` e `nota`;
   - caso isolado: `gastos_recategorizar` com `ids` e `categoria`;
   - alguém devolveu parte de uma compra (jantar dividido, compra para outra pessoa, reembolso da empresa ou do plano): `gastos_ligar_reembolso` com `reembolso_id` (a entrada) e `compra_id` (a saída). Só a diferença conta como gasto, e a entrada deixa de ser receita. Ligue quando valor, data e nome deixarem claro; na dúvida, pergunte. `gastos_desligar_reembolso` desfaz;
   - estorno, compra de terceiro ou lançamento duplicado: `gastos_ignorar` (`fora_do_resultado: true` mantém no saldo e tira de gastos/receitas; `ignorado: true` tira de tudo);
   - gasto em dinheiro vivo, reembolso ou ajuste à mão: `gastos_criar_lancamento` (e `gastos_editar_lancamento` para corrigir data, descrição, valor ou nota);
   - contas recorrentes (aluguel, internet, assinaturas): `contas_fixas_listar` e `contas_fixas_salvar` (use `valor_variavel` para luz, água e outras que mudam de valor; a baixa acontece automaticamente quando o lançamento chega no extrato);
   - quanto sobra até o salário, faturas a vencer e assinatura que subiu de preço: `proximos_dias`. O livre não
     desconta o gasto do dia a dia; se `cartoes_sem_vencimento` vier preenchido, peça ao usuário o dia do vencimento
     (ele informa em **Gastos › Próximos dias**), porque essa fatura ficou fora da conta.
   - para desfazer: `gastos_recategorizar` com `automatica: true`, ou `gastos_remover_regra`.
   Use as categorias de `gastos_categorias`; crie uma nova só quando nenhuma servir, com `gastos_criar_categoria`
   (idempotente). Para excluir, `gastos_excluir_categoria` com `destino` (ex.: `Outros`, ou `automatica` para
   devolver cada lançamento à categoria automática); sem destino, a exclusão é bloqueada se houver lançamentos,
   regras ou metas nela. Nunca exclua sem o usuário pedir; `gastos_restaurar_categoria` desfaz.
4. **Confirme:** chame `gastos_resumo` de novo.

Regras de conduta:

- Antes de criar mais de 3 regras ou mexer em mais de 20 lançamentos, mostre a lista ao usuário e peça confirmação.
- Categorias internas (`Investimentos`, `Pagamento de fatura`, `Transferência própria`, `Transferência entre
  titulares`) tiram o valor de receitas e despesas. Use-as só quando o dinheiro de fato não saiu do patrimônio.
- Ao final, diga o que mudou (quantos lançamentos, efeito em reais por categoria) e que o resultado aparece em
  **Gastos** (Resumo, Lançamentos e Contas fixas). Se o usuário quiser guardar ou mandar o resultado, ofereça
  `relatorio_exportar` (com as categorias já corrigidas) ou `gastos_exportar_csv`.
