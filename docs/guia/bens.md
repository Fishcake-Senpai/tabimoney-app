# Bens

A área de **Bens** coloca imóveis, veículos e outros bens físicos no seu patrimônio. Ela mostra quanto cada um vale,
quanto custa por ano e como o valor mudou desde a compra.

![Tela de bens](../imagens/bens.png)

## Cadastrar um bem

Use **Adicionar › Novo bem**. Nome, tipo e valor atual bastam para começar. Com o valor e a data de aquisição, o app
também mostra quanto o bem valorizou ou perdeu.

- **Imóvel:** bairro, cidade, áreas, quartos, padrão e conservação ajudam a IA a achar imóveis parecidos.
- **Veículo:** marca, modelo, ano, código FIPE e UF servem para a tabela FIPE e o IPVA.
- **Custos:** IPTU ou IPVA, seguro, condomínio e aluguel entram nos indicadores.

O valor pode ficar fixo até você mudar, seguir uma taxa por mês ou por ano, ou vir de uma avaliação da IA.

No Início, o cartão **Bens** mostra o valor deles e o total junto com o patrimônio financeiro. Remover um bem o tira do total.

## Avaliação pela IA

Com um agente [conectado](ia.md), peça “quanto vale meu apartamento hoje?” ou “atualize o valor do meu carro”.

- **Imóveis:** o agente pesquisa anúncios parecidos. O app ajusta as diferenças de área, padrão e conservação, descarta
  os valores fora da curva e devolve uma faixa de preço com grau de confiança. O método segue a ideia da NBR 14653-2.
- **Veículos:** o agente consulta a FIPE em mais de uma fonte. O app calcula o IPVA do estado, a depreciação e o custo
  total por mês.

Cada bem tem um cartão com o valor, a faixa de mercado e a confiança. Clique nele para abrir o detalhe, que guarda o laudo, as fontes e o histórico de avaliações. É uma estimativa para acompanhar o patrimônio e não
substitui o laudo de um profissional. O roteiro orienta o agente a não enviar endereço completo, placa ou CPF nas
buscas.

## Levar os custos para o orçamento

Os botões **Criar conta fixa de IPTU**, **IPVA** e **Seguro** transformam o custo anual em uma conta fixa. Ela passa a
aparecer em [Contas fixas](gastos.md#contas-fixas) e em [Próximos dias](gastos.md#próximos-dias).
