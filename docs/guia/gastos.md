# Gastos e orçamento

O Tabimoney foi feito para responder três perguntas: **para onde foi o dinheiro**, **quanto ainda posso gastar** e
**o que mudou**. Esta página mostra onde cada resposta aparece.

## Início

A página inicial abre com uma frase: quanto você tem e quanto isso mudou em 30 dias. Abaixo vêm:

- a linha do patrimônio, com o valor no começo do período e quanto mudou até hoje (em **Total** ou **Por classe**);
- quanto está livre até o próximo salário;
- gastos do mês e quanto ainda cabe por dia no orçamento;
- total investido e a variação do dia;
- saldo em conta e fatura do cartão;
- valor dos bens físicos, se houver;
- últimos lançamentos;
- o que pede atenção em **Revisar**.

Use o seletor **Casa / pessoa** no menu Casa para ver só as contas de um titular. O ícone de olho esconde os valores.

## Gastos › Resumo

![Tela de gastos](../imagens/gastos.png)

A frase do alto diz quanto você gastou e quanto ainda cabe por dia; a barra logo abaixo compara o gasto com o
orçamento e o risco nela marca em que ponto do mês você está. O resumo mostra o gasto do mês por categoria, com seletor de mês. Ao lado, **O que mudou** lista as categorias que
variaram mais de 15% e R$ 50 em relação à média recente.

O botão **Mês a mês** abre uma tabela com os últimos 6 meses fechados e o mês corrente, com:

- a variação do último mês contra a média dos 3 anteriores;
- a variação dos últimos 3 meses contra os 3 anteriores;
- o total de receitas, despesas e o que sobrou.

O quadro com o que **entrou**, **saiu** e **sobrou** compara receitas e despesas em 6M, 12M, 24M, 36M ou em todo o histórico.

## Lançamentos e categorias

Em **Gastos › Lançamentos**, você pode:

- buscar por nome, categoria, conta, nota ou valor no histórico inteiro, e filtrar por categoria, conta, período e valor;
- usar **Adicionar › Novo lançamento** para registrar dinheiro vivo, reembolsos ou ajustes à mão (com sugestão de descrição pelo histórico);
- clicar em um lançamento para editar descrição, data, valor, categoria, nota, anexar **comprovantes** (PDF ou imagem, salvos localmente) ou marcar como **Fora do resultado** (conta no saldo, sai de gastos/receitas) ou **Ignorado** (some de saldos e relatórios; use **Mostrar ignorados** para rever);
- clicar em **Selecionar** e marcar vários lançamentos para **recategorizar em lote**, ignorar, tirar do resultado ou exportar os selecionados em CSV;
- clicar em **Exportar CSV** para baixar o extrato filtrado em formato compatível com planilhas.

A ordem de prioridade da categoria é:

1. **escolha manual** — o que você definiu naquele lançamento;
2. **regra** — texto que contém algo (ex.: “UBER” → Transporte);
3. **categoria automática** — a sugestão do app.

Marcar **Usar sempre** cria a regra ali mesmo. As regras e as categorias próprias (com ícone) ficam em
**Configurações › Regras** e **Configurações › Categorias**. Nenhuma correção se perde em uma nova sincronização.

Categorias internas — *Investimentos*, *Pagamento de fatura*, *Transferência própria* e *Transferência entre
titulares* — não contam como receita nem como despesa.

## Reembolso ligado à compra

Pagou R$ 200 no jantar e recebeu R$ 150 dos amigos? Em **Lançamentos**, clique na compra ou no Pix que voltou e use
**Ligar um reembolso** (ou **Ligar a uma compra**). O gasto passa a contar como R$ 50, e o Pix deixa de ser receita.

- O desconto entra no mês e na categoria da compra, mesmo que o dinheiro volte em outro mês. Gastos, orçamento,
  relatório e as deduções do Imposto de Renda usam o valor já descontado.
- Uma compra aceita vários reembolsos. Se o reembolso for maior que a compra, o que sobra pode ser ligado a outra;
  sem outra ligação, a sobra conta como antes.
- O extrato e o saldo das contas não mudam. **Desligar** desfaz a ligação.

## Próximos dias

![Tela Próximos dias](../imagens/proximos-dias.png)

**Gastos › Próximos dias** responde quanto do saldo em conta está livre até o próximo salário. O app parte do saldo de
hoje e desconta, dia a dia:

- as faturas dos cartões, com as parcelas e assinaturas que ainda vão cair;
- as contas fixas, inclusive as atrasadas, e o que costuma sair todo mês e você não cadastrou;
- o DARF da bolsa ainda não pago.

O salário é esperado pelo dia e pelo valor dos últimos meses. Sem salário nos lançamentos, a conta vale por 30 dias. O
livre não desconta o gasto do dia a dia; por isso a tela diz quanto ele dá por dia. Se o saldo não vai dar, o aviso
também aparece em **Revisar**.

O vencimento da fatura vem do banco, quando ele informa pelo Open Finance. Quando não informa, o app estima pelo dia em
que você costuma pagar. Em **Vencimento dos cartões**, o lápis acerta os dias de vencimento e de fechamento.

### Assinatura que subiu de preço

Quando uma cobrança mensal igual por pelo menos 3 meses fica mais cara, o app mostra o preço antigo, o novo e quanto
isso custa a mais por ano. **Está certo** tira o aviso; se subir de novo, ele volta. Em assinaturas em dólar, vale o
preço em dólar: a variação da cotação não conta como aumento.

## Contas fixas

Em **Gastos › Planejamento › Contas fixas**, cadastre despesas ou receitas recorrentes (semanal, quinzenal, mensal, trimestral ou anual), com ajuste opcional para o próximo dia útil no fim de semana.

Quando a cobrança chega por Open Finance ou importação, o app faz a **baixa automática**, trocando o previsto pelo lançamento real sem contar em dobro. O que ainda não caiu aparece como **A vencer** ou **Atrasada**, com opção de dar baixa manual. As atrasadas também aparecem em **Revisar**.

Para contas que mudam de valor, como luz e água, marque **O valor varia todo mês**: a baixa olha só o texto do extrato. O lápis ao lado de cada conta abre a edição.

## O que entra como receita

Receitas são entradas em conta com categoria **Salário**, **Proventos**, **Pix e transferências** ou **Outros**.
Qualquer outra entrada, como estorno no cartão, abate a despesa da categoria. Uma entrada
[ligada a uma compra](#reembolso-ligado-à-compra) abate aquela compra e não conta como receita.

Compra e venda de ações, aplicações, resgates e previdência são *Investimentos* mesmo quando a origem as rotula como
compra. O dinheiro que apenas mudou de conta não vira receita nem despesa.

## Orçamento do mês

Em **Gastos › Planejamento**, cada meta mostra em um card:

- o que você gastou e o que ainda cabe por dia;
- a projeção do mês e a situação da meta: **no ritmo**, **perto do limite**
  (chegou ao percentual de aviso, mas a projeção cabe), **em risco** (a projeção passa do limite) ou **estourou**;
- o histórico dos últimos 6 meses;
- o que está sem meta.

Na projeção, gastos fixos (aluguel, assinaturas, parcelas e contas fixas) contam uma vez. Só o gasto variável segue o
ritmo do mês.

Sem metas ainda, o app sugere limites pela média dos seus últimos 3 meses e cria todas com um clique. As metas de
gastos são da casa, mesmo com mais de um titular.

As recomendações do orçamento aparecem em **Revisar › Sugestões da IA**: ajustar, criar ou remover meta, ou onde economizar. Você
aplica com um botão; nada muda sozinho.

## Pendências e conciliação

**Revisar › Pendências** mostra:

- divergências entre saldo e movimentações;
- transferências próprias sem o outro lado (conta não conectada);
- avisos de fundamentos dos ativos;
- pares conciliados, recolhidos.

O app casa saídas e entradas de mesmo valor entre contas próprias e cartões. O que não fecha fica listado para você
resolver. As regras completas estão em [Conexões e importação](conexoes-e-importacao.md#conciliação-entre-contas).

## Relatório do período

O botão **Relatório** em Gastos gera um HTML do mês, trimestre ou ano, que abre sozinho e funciona offline. O
relatório mascara contas e nomes em Pix; use `--sem-mascara` na linha de comando se quiser mostrar tudo. Também é
possível tirar o extrato com `--sem-extrato`.

```bash
financas.bat relatorio exportar --periodo mes
financas.bat relatorio exportar --periodo trimestre --referencia 2026-07
```

## Dicas

- **Corrija na origem:** uma regra bem-feita evita dezenas de correções futuras.
- **Compare com a média, não com o mês passado:** um mês atípico distorce a leitura; o app usa 3 meses como base.
- **Use o orçamento como limite, não como culpa:** a projeção serve para você decidir antes do fim do mês.
- **Feche o mês:** confira as pendências antes de comparar os meses.

Para conectar os bancos e importar arquivos, veja [Conexões e importação](conexoes-e-importacao.md). Para as metas de
investimento, veja [Investimentos](investimentos.md).
