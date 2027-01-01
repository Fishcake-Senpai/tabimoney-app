# Changelog

Todas as mudanças relevantes do Tabimoney ficam registradas aqui.

O formato segue o [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/) e as versões seguem o
[Versionamento Semântico](https://semver.org/lang/pt-BR/). As regras de numeração e o passo a passo de
lançamento estão em [docs/versionamento.md](docs/versionamento.md).

Enquanto a versão for `0.x`, o projeto está em desenvolvimento inicial: versões novas podem mudar o esquema da
base (sempre por migração automática) e o contrato da CLI.

## [Não lançado]

## [0.26.0] - 2027-01-01

### Adicionado
- **Busca geral**: a lupa no alto de cada tela, ou `Ctrl+K` (`⌘K` no Mac), acha telas, lançamentos, ativos, categorias, contas fixas, renda fixa, bens e análises. Roda no seu computador e respeita o titular escolhido.
- **Uma frase abre cada tela** e responde à pergunta principal dela, como "Você gastou R$ 922 em janeiro. Cabem R$ 261 por dia até o fim do mês.". O modo discreto também esconde os valores da frase.
- **Guia de Bens** na documentação: cadastro, avaliação pela IA e custos no orçamento.

### Alterado
- **Telas redesenhadas**: textos e botões maiores, abas em pílula, cartões brancos sem contorno e menos números por tela. No celular, os números de apoio viram uma lista só.
- **Início**: a linha do patrimônio fica solta na página, com o valor do começo do período e quanto mudou.
- **Gastos**: a barra do orçamento fica logo abaixo da frase, com a marca do dia do mês.
- **Lançamentos**: um cartão por dia. As caixas de seleção só aparecem depois de clicar em **Selecionar**.
- **Investimentos**: metas e próximo aporte vêm antes dos gráficos.
- **Bens**: um cartão por bem, com valor, variação, faixa de mercado e confiança; o detalhe do escolhido abre embaixo.
- **Impostos**: a estimativa compara os dois modelos lado a lado, e o cálculo linha por linha abre em uma janela.
- **Revisar**: itens agrupados em **Com prazo**, **Para conferir** e **Sugestões da IA**, cada um com o botão que resolve. As sugestões de orçamento podem ser aplicadas dali.
- **Previdência**: a lista de aportes do ano mostra os seis primeiros, com **Ver todos**.
- **README novo**, com as telas novas, a busca geral, Próximos dias, Bens, reembolsos, gestão a dois e backup, além de perguntas frequentes.
- **Guias**: textos e imagens acompanham o menu e as abas de hoje.

### Corrigido
- **Pendências no celular**: o nome do ativo ou da conta com divergência não aparecia. Agora ele fica acima do campo de anotação.
- **Abas no celular**: a aba atual podia abrir fora da tela. Agora ela sempre aparece.
- **LEIA-ME e manual de conexões**: o caminho de Encerrar e de Configurações apontava para o menu antigo.

## [0.25.0] - 2027-01-01

### Adicionado
- **Próximos dias**, em Gastos: quanto do saldo está livre até o próximo salário e quanto isso dá por dia, com faturas, parcelas, contas fixas, o que costuma sair todo mês, DARF e salário esperado, dia a dia. O Início mostra o resumo, e Revisar avisa quando o saldo não vai dar. Também no MCP (`proximos_dias`) e na CLI (`proximos-dias`).
- **Aviso de assinatura que subiu de preço**, em Próximos dias e em Revisar, com quanto custa a mais por ano. **Está certo** aceita o preço novo.
- **Faturas do cartão pelo Open Finance**: vencimento, fechamento e valor, nos bancos que informam. Nos outros, o vencimento é estimado pelos pagamentos e pode ser acertado em Próximos dias.

### Corrigido
- **Demonstração**: nas primeiras semanas do ano, a tela de Imposto de Renda da bolsa aparecia vazia. Agora ela sempre tem uma venda e um provento no ano corrente.

## [0.24.0] - 2026-12-31

### Adicionado
- **Reembolso ligado à compra**: em Lançamentos, ligue o Pix ou estorno que voltou à compra. Pagou R$ 200 e recebeu R$ 150, o gasto conta como R$ 50 no mês e na categoria da compra, e a entrada deixa de ser receita. Vale para gastos, orçamento, relatório, CSV (coluna **Valor após reembolso**) e deduções do Imposto de Renda. Também no MCP (`gastos_ligar_reembolso` e `gastos_desligar_reembolso`) e na CLI.
- **Backup que abre em outro computador**: com a **senha do backup** (Configurações › Dados e backup), a cópia sai em `.tabimoney`, leva os comprovantes e restaura em qualquer computador com o Tabimoney.
- **Backup semanal** automático, com as últimas 8 cópias. Com a senha criada, dá para escolher a pasta, como um disco externo ou a nuvem.
- **Sincronização diária dos bancos**, logo depois de abrir o app. Dá para desligar em Configurações › Open Finance.
- **Avisos de conexão em Revisar** e em Configurações: autorização vencida ou perto de vencer, falha na sincronização e banco sem dados novos. Os agentes recebem os mesmos avisos em `avisos_conexao`, na ferramenta `status`.

### Alterado
- **Navegação nova**: seis lugares no menu (Início, Gastos, Investimentos, Bens, Impostos e Revisar). **Patrimônio** agora se chama **Bens**. Os endereços das telas não mudaram.
- **Revisar** (`/revisar`): reúne o que pede atenção, com abas para pendências, sugestões da IA e análises. O número no menu substitui o sino.
- **Botão Adicionar** em toda tela: importar arquivo, novo lançamento, conta fixa, bem ou aporte na previdência.
- **Menu Casa**, no pé do menu lateral: titular, sincronizar, configurações, atualizações e encerrar. A barra do topo saiu.
- **Menos abas**: em Gastos, **Planejamento** junta orçamento e contas fixas; em Investimentos, **Ativos** junta ações e FIIs, renda fixa e previdência.
- **Lançamentos**: filtros por conta, período e valor, que também valem para o CSV. O botão **Novo lançamento** saiu do cabeçalho; ele está em **Adicionar**.
- **Orçamento**: situação nova **Perto do limite**, para a meta que chegou ao percentual de aviso mas deve fechar o mês dentro do limite. **Em risco** fica só para quando a projeção passa do limite.
- **Contas fixas**: botão **Editar**, campo de nota e opção **O valor varia todo mês** (luz, água), também no MCP (`valor_variavel`) e na CLI (`--valor-variavel`).
- **Revisar**: mostra contas fixas atrasadas e metas perto do limite, e o número no menu soma tudo o que está na lista.
- **Ativos**: posições encerradas ficam em uma lista à parte, com o resultado da venda.

### Corrigido
- **Backup de versão anterior** era recusado na restauração. Agora ele passa pelas migrações e entra.
- **Autorização vencida na Pluggy** devolve listas vazias, e a sincronização zerava a renda fixa e trocava o nome das contas. Agora conta como falha e os dados ficam.
- Os botões **Novo lançamento** e **Nova conta fixa** não abriam o formulário.
- Valores longos apareciam cortados com reticências nos cards do celular.
- **Projeção do orçamento**: aluguel, assinatura, parcela e conta fixa eram multiplicados pelo ritmo do mês e viravam alarme falso. Agora contam uma vez, e o fixo que ainda não caiu entra pelo valor de sempre.
- **Busca em Lançamentos**: só olhava os 150 lançamentos carregados. Agora procura no histórico inteiro, por nome, categoria, conta, nota ou valor, sem diferenciar acentos.
- **Contas fixas de valor variável** ficavam atrasadas mesmo pagas, porque a baixa exigia diferença de até 5%.
- **Bens**: preço por m², áreas e fatores apareciam fora do formato brasileiro ou cortados.
- **Ativos › Por classe**: o percentual era sobre o patrimônio inteiro, não sobre ações, FIIs e ETFs.
- **Gastos no celular**: receitas, despesas e sobra quebravam em duas linhas e encostavam na barra.
- **Demonstração**: as contas fixas de exemplo não batiam com o extrato e apareciam atrasadas.

## [0.23.2] - 2026-12-29

### Corrigido
- **Proventos retidos no Saldo de Investimentos (ex.: nova regra do Nubank)**: a aba **Investimentos › Proventos** (`/rendimentos`) passou a usar os eventos de proventos da corretora (`investment_event`, com a deduplicação por prioridade de fonte do `Book`) como fonte primária, complementando com créditos em conta categorizados como `Proventos` que não tenham par em até 5 dias. Com isso, dividendos, JCP e rendimentos aparecem na data de pagamento com o ativo identificado mesmo quando ficam acumulados na corretora ou são resgatados em lote como transferência própria, sem duplicar os meses anteriores.
- **Demonstração (`/conciliacao`)**: a transferência sem par de exemplo foi movida de 2 meses para 1 mês atrás para nunca expirar da janela de 60 dias.

## [0.23.1] - 2026-12-23

### Alterado
- **Desempenho na troca de telas (backend, banco e navegador)**:
  - **Cache em memória versionado entre requisições (`db.cached`)**: mantém `Book`, lançamentos, configurações, conciliação, sino de pendências, titulares, metas, orçamento, patrimônio e fundamentos prontos em memória entre navegações, com invalidação imediata em qualquer escrita local (`db.transaction()`, `db.session()`, restauração) ou externa (MCP/CLI via assinatura do arquivo e `-wal`) e na virada do dia.
  - **Cálculo de carteira e patrimônio mais rápido**: `Book.series()` reescrita com cursores lineares (`O(dias + eventos)`), `Book.twr()` com busca binária, `Book.net_worth_today()` em `/patrimonio` sem montar a série histórica inteira, e `PRAGMA cache_size = -16000` (16 MB).
  - **Fim de N+1 e I/O repetido em Configurações**: `spending.categories_overview()` reduzida de ~75 queries para 3; busca do Claude Desktop (Microsoft Store) cacheada por `mtime` da pasta `Packages`; modo demo não varre mais arquivos locais de IA.
  - **Cache HTTP de assets estáticos e GZip**: `/static/*` e `/favicon.ico` agora usam cache no navegador (com `?v=` imutável para CSS/JS e sem abrir conexão com o banco), mantendo `Cache-Control: no-store` em todas as páginas financeiras; respostas acima de 1 KB são comprimidas com GZip.
  - **JavaScript mais leve no carregamento**: `markMoney()` roda sob demanda quando o modo discreto está desligado, `Intl.NumberFormat` fica em cache e timestamps dos gráficos são pré-calculados.
  - **Testes de regressão de desempenho** em `tests/test_desempenho.py`.
- **Workflows do Mac no GitHub Actions**: `pytest (mac)` passou a rodar em `macos-15-intel` e o build `mac-apple-silicon` foi separado em `.github/workflows/mac-apple-silicon.yml`, que anexa o zip nativo M1–M4 ao Release automaticamente (ou por disparo manual) sem travar PRs nem lançamentos quando os runners arm64 do GitHub estiverem sem capacidade.

## [0.23.0] - 2026-12-22

### Alterado
- **Logo novo**: um T com chifres de boi, em SVG, no menu, no favicon, nos ícones do Windows e do Mac, no relatório exportado e no manual. O mascote antigo saiu. Os ícones são gerados de um desenho só por `packaging/marca.py`.
- **Cores e fontes novas**: verde-mata na marca, no botão principal e na linha do patrimônio, fundo levemente esverdeado e Bricolage Grotesque nos títulos e valores grandes (Inter no resto), nos temas claro e escuro, no relatório exportado e no manual.
- **Tema claro como padrão**: vale para quem nunca escolheu um tema. Quem já escolheu em Configurações › Aparência continua com o seu.
- **Gráfico de patrimônio**: o boi do logo marca a ponta da linha.

## [0.22.0] - 2026-11-21

### Adicionado
- **Gestão de patrimônio com IA (`/patrimonio`)**: cadastro de imóveis, veículos e outros bens físicos com regras de valorização/depreciação e integração ao patrimônio total no Início.
- **Avaliação de imóveis (ABNT NBR 14653-2) e veículos (FIPE/IPVA/TCO)**: motor de homogeneização de comparáveis (fator de oferta 0,90/0,97, área, terreno, padrão, conservação, expurgo de outliers, faixa piso–mediana–teto e grau de confiança), tabela de alíquotas de IPVA por UF e KPIs patrimoniais (preço/m², Rental Yield bruto, Cap Rate/NOI, carregamento anual, spread vs. CDI líquido, depreciação e TCO mensal).
- **Atalho para Contas Fixas**: botões na tela de Patrimônio para transformar IPTU, IPVA e Seguro estimados em contas fixas recorrentes.
- **Agentes (MCP, CLI e roteiro `patrimonio`)**: novas ferramentas e comandos `patrimonio_contexto`, `patrimonio_salvar`, `patrimonio_remover`, `patrimonio_simular_avaliacao` (cálculo puro sem gravar) e `patrimonio_registrar_avaliacao`, novo roteiro `patrimonio.md`, modelo de laudo `modelo-relatorio-patrimonio.md` e exemplos válidos.
- **Demonstração**: atualizada com imóvel (Apartamento Vila Mariana, laudo NBR 14653-2 com expurgo de outlier) e veículo (Corolla XEi 2022, FIPE + IPVA + TCO).

### Corrigido
- **Desempenho na troca de telas com base criptografada (SQLCipher)**: cada requisição HTTP agora reutiliza uma única conexão SQLCipher (`db.connection_scope()`), mantendo o cache de páginas quente e reduzindo de 23–84 conexões por tela para 1 (~3x a 4x mais rápido).

## [0.21.0] - 2026-11-21

### Adicionado
- **Lançamentos manuais e edição**: botão **Novo lançamento** em Gastos › Lançamentos (com sugestão de descrição pelo histórico, conta Carteira/dinheiro ou conta conectada, nota e opção "Tirar do resultado"), edição de descrição, data, valor, categoria e nota no painel lateral, e exclusão reversível de lançamentos manuais.
- **Ignorar lançamento e tirar do resultado**: opções por lançamento (e em lote) para ignorar completamente (`is_ignored`, com alternador **Mostrar ignorados**) ou tirar de receitas, despesas e orçamento mantendo no saldo (`exclude_from_pnl`), além de suporte por categoria.
- **Recategorização e ações em lote** na tela de Lançamentos: seleção múltipla com barra de ações para recategorizar, ignorar, tirar do resultado ou exportar os selecionados em CSV.
- **Exportar lançamentos em CSV**: botão **Exportar CSV** na tela de Lançamentos (UTF-8 com BOM e separador `;`, respeitando filtros ou seleção).
- **Desfazer importação**: botão **Desfazer** no histórico de importações (`/importar`), removendo o lote gravado (lançamentos com exclusão reversível; posições/eventos/saldos recalculados automaticamente).
- **Pendências que não voltam**: botão **Dispensar** em Pendências (`/conciliacao`) para transferências sem par e divergências de posição/saldo, com expiração automática de 60 dias para transferências antigas sem par.
- **Contas fixas com baixa automática**: nova aba **Contas fixas** em Gastos (`/contas/fixas`), com frequências de semanal a anual, ajuste para dia útil no fim de semana, status derivado (baixada, a vencer, atrasada) e casamento automático com lançamentos importados/sincronizados sem duplicar.
- **Comprovantes nos lançamentos**: anexo de PDF/PNG/JPG/WEBP no painel lateral de cada lançamento (salvo localmente em `attachments/`), com indicador na lista, download e remoção.
- **Agentes (MCP e CLI)**: novas ferramentas e comandos `gastos_criar_lancamento`, `gastos_editar_lancamento`, `gastos_ignorar`, `gastos_exportar_csv`, `importacao_desfazer`, `pendencia_dispensar`, `contas_fixas_listar`, `contas_fixas_salvar` e `contas_fixas_remover`.
- **Demonstração**: atualizada com contas fixas (Aluguel, Vivo Fibra, Academia) e lançamento manual em dinheiro.

## [0.20.0] - 2026-11-14

### Segurança
- **Base local criptografada com SQLCipher 4** (AES-256-CBC com HMAC-SHA512). O arquivo `financas.sqlite3` não tem
  mais o cabeçalho SQLite em texto claro. A chave é composta por 32 bytes aleatórios guardados no cofre do sistema
  (Gerenciador de Credenciais ou Porta-chaves), separada do banco.
- **Migração automática e verificada** de bases antigas: cópia plaintext, checkpoint do WAL, `sqlcipher_export`,
  fingerprint lógico de esquema e linhas, troca atômica e rollback se a inicialização falhar.
- **Backups novos criptografados**, conversão automática dos backups antigos em texto claro e restauração
  compatível com backups antigos, que são re-criptografados ao restaurar.
- Backups que não puderem ser convertidos ficam como estão e o motivo vai para o log; nenhum é apagado.
- O restaurador do atualizador aceita o backup plaintext da versão anterior e o backup criptografado novo.

### Corrigido
- **Reversão da atualização com um clique**: o vigia prepara o cofre antes de o app antigo sair e conclui a
  restauração mesmo se algo inesperado falhar; a versão anterior volta com os dados do backup.

### Alterado
- **README** reescrito para quem chega de fora: proposta, capturas da demonstração, download, privacidade e links
  para a documentação, sem o detalhamento técnico que agora fica nos guias.
- A tela **Dados e backup** informa que o banco e os backups novos são criptografados.
- **Documentação pública reorganizada** em `docs/README.md`, com guias de instalação, primeiros passos, conexões,
  gastos, investimentos, imposto de renda, IA e privacidade, além do guia de desenvolvimento e da referência dos
  agentes.
- Teste de documentação confere links relativos e páginas fora do índice.

### Removido
- Especificações e planos internos antigos de `docs/superpowers/`, substituídos pelos guias públicos e pelo
  contrato com agentes. As referências nos comentários do código foram atualizadas.

## [0.19.0] - 2026-10-28

### Adicionado
- **Imposto de renda**, item novo do menu, com quatro abas e as regras de 2025 e de 2026 (Lei 15.270: isenção até
  R$ 5 mil, redutor anual, retenção de dividendos e tributação mínima acima de R$ 600 mil):
  - **Estimativa**: cadastre o salário bruto (CLT), o pró-labore e o faturamento da sua empresa (PJ) ou outra renda,
    e os dependentes. O app calcula INSS e imposto retido mês a mês, o 13º à parte, o ajuste nos modelos completo e
    simplificado, o melhor modelo e quanto vai restituir ou pagar. Para PJ no Simples, mostra o DAS, o fator R e o
    pró-labore mínimo para o Anexo III. Compara o líquido esperado de cada mês (com as férias e o 13º no mês deles) com
    o salário que entrou no extrato.
  - **PGBL**: limite de 12% da renda tributável, quanto você já aportou, quanto falta e quanto completar o limite
    economiza, comparado com o melhor modelo (quando o simplificado ganha, o app avisa que o PGBL não ajuda este ano).
    Dá para simular um aporte extra.
  - **Ações e fundos**: apuração mês a mês das vendas em bolsa, com preço médio juntando todas as corretoras,
    isenção de R$ 20 mil das ações e units, day trade e FII em separado, prejuízo compensado nos meses seguintes,
    IRRF, DARF com vencimento (abaixo de R$ 10 acumula) e o botão para marcar como pago. Mostra quanto ainda dá para
    vender de ações no mês sem imposto, bens e direitos em 31/12 pelo custo e os proventos do ano. Pendências
    (ticker 11 sem classe, bonificação sem custo, venda sem preço médio, prejuízo de antes do histórico, posição que
    a corretora mostra e o histórico de operações não explica) aparecem antes do resultado, com o caminho para
    resolver. Ticker 11 que a corretora chama de ação e o app não conhece vira pergunta, em vez de unit.
  - **Deduções**: dê um tipo às categorias (Saúde, Educação) e os lançamentos passam a contar; farmácia, academia,
    curso livre e material escolar ficam de fora sozinhos. Por prestador, com CPF/CNPJ, quem foi atendido e
    reembolso; despesas pagas fora do extrato entram à mão. Educação respeita o limite por pessoa.
  - **Declaração**: o passo a passo ficha por ficha, na ordem do programa da Receita, com botão de copiar em cada
    valor (rendimentos, isentos, exclusivos, renda variável, bens e direitos, pagamentos efetuados) e o checklist
    de documentos. Provento que a corretora manda sem dizer se é dividendo ou JCP aparece com o aviso para conferir
    no informe.
- Previdência: registre cada aporte dizendo quem pagou, você ou a empresa (só o seu deduz no PGBL), em folha ou
  não, com repetição mensal até dezembro. Débitos do extrato que parecem aporte viram sugestão.
- Aviso automático: passado março, se as regras do IR do app não foram revisadas para a declaração do ano, o sino
  avisa que os números podem estar desatualizados e pede para atualizar o Tabimoney. O aviso some quando a
  atualização traz os parâmetros revisados.
- No Início: DARF da bolsa a vencer, PGBL que falta (de outubro a dezembro) e a declaração aberta (março a maio).
- Agentes de IA: roteiro `imposto-renda` e as ferramentas `ir_contexto`, `ir_estimativa`, `ir_acoes`,
  `ir_declaracao`, `ir_fonte_salvar`, `ir_dependente_salvar`, `ir_previdencia_oficial`, `ir_deducao_marcar`,
  `ir_deducao_adicionar`, `ir_pendencia_resolver` e `previdencia_aporte_registrar` (CLI: `financas ir ...` e
  `financas previdencia aporte`). O ciclo completo passa a olhar o IR.
- Demonstração com perfil fiscal do casal, despesas dedutíveis e não dedutíveis, aportes de PGBL e vendas de ETF
  e FII.

### Corrigido
- Botão Copiar quando o navegador não libera a área de transferência: o valor agora é copiado mesmo assim.
- Relatório do período: o gráfico de parcelas a vencer não estoura mais a largura da tela do celular; rola dentro
  do próprio cartão.

## [0.18.0] - 2026-10-16

### Adicionado
- **Relatório do período em HTML**: em Gastos, o botão **Relatório** gera o relatório do mês, do trimestre ou do
  ano num arquivo só, que abre em qualquer navegador sem internet (dá para imprimir ou salvar em PDF). Traz os
  números do período contra a média dos anteriores, um resumo em poucas frases, gasto por categoria, orçamento,
  ritmo do mês, maiores gastos e estabelecimentos, contas e assinaturas que se repetem, parcelas a vencer,
  receitas, aplicações, patrimônio e o extrato completo com busca. Tema claro e escuro e o olho que esconde os
  valores.
- Por padrão, o relatório mascara números de conta e nomes de pessoas em Pix; dá para desligar na hora de exportar.
- Agentes de IA exportam o relatório com a ferramenta `relatorio_exportar` (CLI: `financas relatorio exportar`).
- Demonstração com compras parceladas em andamento.

### Corrigido
- Categorias em ordem alfabética nas listas suspensas: uma categoria criada entra no lugar dela, não no fim da
  lista. Na troca de categoria de um lançamento, a lista vem em grupos (Gastos, com Outros no fim; Receitas;
  Movimentações internas) (#8).

## [0.17.0] - 2026-10-16

### Adicionado
- Atualização com um clique no Windows: o aviso de versão nova ganha o botão **Atualizar agora**. O app baixa a
  versão nova, confere o arquivo, faz backup dos seus dados, troca o Tabimoney.exe no mesmo lugar e reabre sozinho,
  mostrando o progresso numa página. Se a versão nova não abrir, ele volta para a anterior e restaura a base. A
  primeira atualização para esta versão ainda é manual; no Mac, por enquanto, continua o botão Baixar.
- Cada Release publica um `SHA256SUMS.txt` com o hash de cada zip.

## [0.16.0] - 2026-10-06

### Adicionado
- Yahoo Finance como reserva da brapi nas cotações e no Ibovespa: quando a brapi recusa um ativo (o plano
  gratuito passou a recusar quase todos), a cotação vem do Yahoo, sem chave. O Yahoo também completa, uma vez, o
  histórico antigo que a brapi não traz, desde a primeira posição ou operação da carteira. Na atualização de
  fundamentos, sem a brapi, o valor de mercado sai da cotação guardada e do total de ações informado à CVM.

### Alterado
- Gráficos históricos com períodos de 24 e 36 meses e todo o histórico disponível, incluindo fluxo de caixa,
  gastos por categoria, proventos e rentabilidade mensal. Navegação de Gastos aceita meses anteriores a 12 meses.
- Demonstração com mais de três anos de cotações, gastos e rendimentos para exercitar os períodos longos.

### Corrigido
- Histórico dos investimentos independente da cobertura dos extratos bancários: contas recentes não escondem
  cotações antigas. O patrimônio total começa onde há extrato das contas e informa quando começa esse trecho.
- Rentabilidade acumulada: num período maior que o histórico da carteira (ex.: 24M com um ano de carteira),
  CDI e Ibovespa partem do zero junto com a carteira, em vez de acumular os meses anteriores a ela.
- Primeiro ponto de “Tudo” incluído na rentabilidade acumulada, com base zero. Períodos de meses respeitam
  o calendário, incluindo fins de mês e anos bissextos, em qualquer fuso horário.
- Volatilidade calculada por pregões, sem influência de Pix e compras em fins de semana, preservando proventos
  entre pregões.

## [0.15.0] - 2026-10-01

### Alterado
- Interface nova, com cara de aplicativo: um número grande por tela (o patrimônio, o gasto do mês, o total
  investido), três números de apoio e o detalhe a um clique. Cards sem borda, ícones em toda parte, o verde só para
  o que subiu e para a ação principal, e as explicações longas no **?** ao lado de cada título. Guia de design em
  `docs/superpowers/specs/2026-09-30-revamp-ui.md`.
- Menu com quatro destinos: **Início**, **Gastos**, **Investimentos** e **Sugestões**, mais Configurações no
  rodapé. O menu recolhe para só ícones e lembra a escolha.
- Barra do topo em todas as telas: seletor de titular (Casa ou uma pessoa), o olho que esconde os valores, um botão
  **Sincronizar** só (Open Finance e mercado, com o tempo desde a última vez), o sino com o que pede atenção e
  **Importar**. O aviso de versão nova foi para o sino.
- **Início**: patrimônio com a evolução do total (ou por classe), gastos do mês contra o orçamento, investimentos,
  saldo em conta, os últimos lançamentos e o que pede atenção. Na base vazia, boas-vindas com os primeiros passos.
- **Gastos** (antes Conta e cartão) em três abas: **Resumo** (gasto do mês com seletor de mês, por categoria, o que
  mudou, contas e cartões; a tabela mês a mês abre num botão), **Lançamentos** (lista por dia; clicar abre um painel
  para trocar a categoria e, marcando *Usar sempre*, criar a regra ali mesmo) e **Orçamento** (metas em cards,
  criação e edição em janela, sugestões da IA prontas para aplicar).
- **Investimentos** reúne Ações e FIIs, Renda fixa, Previdência, Proventos (antes Proventos e CDI) e Metas em abas,
  com um **Resumo** novo: total investido, evolução, alocação contra as metas, onde aportar e as maiores variações.
- Ações e FIIs mostra 6 colunas nas posições (**Mais colunas** traz o resto e lembra a escolha) e alterna entre
  Posições e Fundamentos. A página de cada ativo ganhou abas (Visão geral, Fundamentos, Resultados, Análises e
  Eventos). Risco, capital aplicado e rentabilidade mês a mês ficam em **Mais números**.
- **Sugestões** (antes Recomendações) virou um feed de cards: as do orçamento com **Aplicar**, as da carteira com o
  peso de hoje e o sugerido; a tese completa abre num painel e as carteiras-modelo ficam recolhidas.
- **Pendências** (antes Conciliação, pelo sino) junta divergências, transferências sem par e os avisos dos ativos.
- Categorias e regras saíram de Gastos para **Configurações › Categorias** e **› Regras**; backup e restauração, de
  Importar para **Configurações › Dados e backup**. **Ver demonstração** fica em Configurações › Geral e nas
  boas-vindas.
- Avisos depois de salvar viram toasts no canto, que somem sozinhos (os de erro ficam até o clique).
- No celular, barra de abas embaixo, com **Mais** para Importar, Pendências e Configurações.
- Manual de conexões atualizado para a barra do topo e as Configurações novas.
- As análises de investimento passam a ser de **longo prazo** (5, 10, 20 anos) e começam perguntando o horizonte e o
  objetivo do investidor; com menos de 5 anos, não fazem análise de compra de ações e FIIs.
- O roteiro `analise-trimestral` virou o **acompanhamento das teses**: a cada balanço, confere os gatilhos que
  quebrariam a tese, atualiza nota e preço e chama a análise completa quando falta tese.
- As **recomendações** distribuem o aporte pelo método de notas (peso-alvo proporcional à nota de qualidade, aporte
  nos ativos mais abaixo do peso, ativo caro espera o próximo aporte) e só sugerem venda com a tese quebrada. Preço
  alto sozinho não é mais motivo de venda.
- O ciclo completo não reanalisa mais por oscilação de preço, só por balanço, aviso ou fato novo.

### Adicionado
- **Configurações › Aparência**: tema escuro (padrão), claro ou o do sistema, e abrir com os valores escondidos.
- Modo discreto: o olho da barra do topo borra todo valor em reais, até nos gráficos.
- Ícone por categoria nas listas; categoria criada por você ganha um ícone escolhido numa grade.
- Ícones Lucide embutidos (`app/static/icons.svg`, gerado por `packaging/icones.py`), sem depender de internet.
- **Análise completa de um ativo para o longo prazo** (roteiro `analise-ativo`, prompt `analise_ativo`), inspirada no
  método de Raul Sena (Investidor Sardinha): pesquisa profunda (RI, Formulário de Referência, CVM, B3, notícias,
  concorrentes e setor), filtro de entrada, checklist de qualidade com 11 perguntas e nota (sim − não), dez anos de
  números, leitura de Philip Fisher, preço por margem de segurança e o que quebraria a tese. Grava a tese no app
  (`kind: "tese"`), que vale 12 meses. Modelo em `docs/agentes/modelo-relatorio-tese.md`.
- **Dez anos de balanço anual** da CVM (DFP) para a análise de longo prazo: `fundamentos contexto` traz `anos`, com
  a série por exercício e o resumo (CAGR de 5 e 10 anos, ROE médio, anos com lucro ou prejuízo). A primeira
  atualização depois de instalar baixa os anos antigos e demora mais; depois, o cache segura.
- **Página do ativo** mostra a tese de longo prazo em destaque, com o papel na carteira (núcleo, complementar ou
  evitar novos aportes), o acompanhamento mais recente logo acima e o aviso de tese vencida (mais de um ano).
- **Horizonte e objetivo do investidor** em **Investimentos › Metas** (5 a 10, 10 a 20 ou mais de 20 anos; renda,
  crescimento ou os dois). As análises da IA perguntam antes de começar e guardam a resposta, por titular. Para
  agentes: `perfil_investidor` e `perfil_definir` no MCP, `financas perfil mostrar|definir` na CLI e `perfil` em
  `carteira contexto`.

### Corrigido
- `fundamentos contexto` não quebra mais para empresa cadastrada que ainda não tem balanço trimestral.

## [0.13.0] - 2026-09-30

### Corrigido
- Mac Intel: o executável não abria o servidor MCP (biblioteca de criptografia compilada contra outro OpenSSL).
  O build agora usa o pacote pronto, com o OpenSSL embutido.

### Adicionado
- Servidor MCP: conecte o seu agente de IA (Claude Desktop, Claude Code, Codex, Cursor, VS Code, Gemini CLI) ao
  Tabimoney e use a IA em qualquer conversa e em qualquer pasta, sem terminal e sem chave de API. O agente lê
  gastos, orçamento, carteira e metas e grava análises, recomendações e correções de categoria, com as mesmas
  proteções do app. O servidor vem dentro do executável (`Tabimoney.exe mcp`).
- **Configurações › Conectar à IA**: para cada agente, a situação (conectado, caminho antigo, último uso), o botão
  **Conectar**, que grava a configuração do agente (com cópia do arquivo antes), e a conexão à mão (ícone `</>`),
  com o comando ou o trecho da configuração. Se nada funcionar, **Configurar pela própria IA** traz um texto para
  colar na conversa, e a própria IA configura a conexão.
- Os roteiros (ciclo completo, gastos, orçamento, metas, análise trimestral e recomendações) chegam a qualquer
  agente pelo servidor: como comandos (no Claude Code, `/mcp__tabimoney__ciclo`) e pela ferramenta `roteiro`.
- Pela IA, o app faz backup sozinho antes da primeira mudança de cada conversa, e cada análise, regra ou
  recomendação guarda o nome do agente que a gravou.
- A entrada `tabimoney-demo` liga a IA à demonstração, para testar um pedido sem tocar nos seus dados.
- Ao abrir, se o executável mudou de pasta, o app corrige o caminho nas conexões que ele mesmo gravou.
- CLI: `financas mcp` (sobe o servidor), `financas mcp clientes`, `financas mcp config --cliente X` e
  `financas mcp instalar --cliente X [--demo]`. `financas gastos listar --deslocamento N` para paginar, e a
  resposta traz `proximo_deslocamento` quando há mais lançamentos.

### Alterado
- Configurações de cara nova, no padrão de app de configuração: as seções (Geral, Open Finance, Titulares,
  Mercado, Conectar à IA e Atualizações) ficam num menu à esquerda e abrem uma de cada vez; cada ajuste é uma linha
  com o valor e a ação; editar abre uma janela; e as explicações saíram da tela e ficaram no **?** ao lado de cada
  título. Os interruptores (cotações diárias, aviso de versão nova) salvam na hora, sem botão.
- A pasta da IA (`%USERPROFILE%\Tabimoney`, `~/Tabimoney` no Mac) entrou em transição para o MCP: o `AGENTS.md`
  indica **Conectar à IA**, os roteiros ficam em `roteiros/` com uma tabela ferramenta → comando, e as skills
  antigas (`.claude/skills/financas*`) são apagadas. O `financas.bat` da pasta continua funcionando.

### Descontinuado
- A pasta da IA sai numa versão futura; use o servidor MCP.

### Removido
- As skills `.claude/skills/financas*` do repositório. Os roteiros passaram para `app/agente/roteiros/`, a fonte
  única que o servidor MCP e a pasta da IA usam.

### Interno
- As operações dos agentes saíram de `app/cli.py` para `app/agente/operacoes.py`; a CLI e o servidor MCP
  (`app/mcp_server/`) chamam as mesmas funções. Dependência nova: `mcp` (SDK oficial, 2.x).
- Testes do servidor: catálogo e anotações das ferramentas, mesma resposta da CLI, importação dos exemplos,
  backup automático, autoria, tarefas longas, roteiros, prompts, resources, tamanho das respostas, nenhum segredo
  nas respostas e o servidor por stdio num processo à parte. Testes da conexão com cada agente, da tela (também
  no navegador) e de `financas mcp`. Nos testes, as configurações dos agentes ficam no home falso, e `claude` e
  `codex` nunca rodam de verdade.

## [0.12.0] - 2026-09-29

### Adicionado
- Demonstração: o botão **Ver demonstração** na visão geral abre o app com dados fictícios de um casal (Lucas e
  Marina), com todas as telas preenchidas. A demo fica numa base separada e usa um cofre de senhas próprio: seus
  dados não aparecem nela e nada do que você fizer na demo chega a eles. Uma faixa no topo lembra que é a demo e
  tem **Recomeçar** e **Sair da demo**. Sincronizar, atualizar mercado, backup e restauração ficam desligados na
  demo. A demo se refaz sozinha a cada dia e a cada versão, então as datas estão sempre atuais.
- CLI: `financas --demo <comando>` roda qualquer comando na demonstração, para testar roteiros de agentes sem
  dados reais.
- Gestão a dois (ou mais): em **Configurações › Titulares**, cadastre quem mais tem contas conectadas. Cada Item
  ID tem um titular, e as contas de quem não é o titular principal ganham o sufixo " · Nome" (ex.:
  "Nubank Cartão · Ana"). Com mais de um titular, o menu lateral mostra o seletor **Casa / cada pessoa**, que
  filtra todas as telas. Metas de gastos continuam sendo da casa.
- Metas de alocação por titular: na visão de uma pessoa, salvar as metas cria metas só dela, e **Usar as metas
  da casa** desfaz.
- Várias conexões Pluggy: cada conexão tem Client ID e Secret próprios (quando cada pessoa tem o próprio app no
  Dashboard Pluggy). Uma conexão com falha não impede as outras. A conexão que já existia vira a "Principal",
  com as mesmas credenciais.
- Pix entre titulares: com o CPF de cada titular (opcional, guardado só como código), o Pix de um para o outro
  vira "Transferência entre titulares", que fica fora de receitas e despesas. Sem CPF, um Pix que sai da conta de
  um titular e entra na do outro com o mesmo valor em até 1 dia também é conciliado. Quando a Pluggy informa o
  CPF do dono do item, ele é preenchido sozinho.
- CLI: `financas titulares` lista titulares, conexões e as contas de cada um. `financas --titular Ana <comando>`
  restringe carteira, metas e gastos a uma pessoa. Os lançamentos passam a trazer o campo `titular`.

### Corrigido
- Dois titulares no mesmo banco apagavam dados um do outro: as contas ganhavam o mesmo nome ("Nubank /
  NuInvest", "Nubank Cartão"), a posição de um ativo que os dois tinham ficava só com a de um, e o saldo de um
  dos cartões sumia.
- Com o Nubank de outro titular conectado, o extrato importado por arquivo deixava de ser vinculado ao Nubank do
  titular principal e podia ser contado em dobro.
- Na Conciliação, no celular, o caminho da base estourava a largura da tela.

### Alterado
- Configurações: o Open Finance ganhou formulários próprios por conexão. Os Item IDs saíram da configuração
  `pluggy_item_ids` e foram para a tabela `pluggy_item` (migração 009, automática).

### Interno
- Testes automatizados (pytest, `tests/`), sem mudança para quem usa o app:
  - abrem todas as páginas com a base vazia e com dados de exemplo;
  - cobrem os formulários principais, as categorias, o aviso de versão, a linha de comando e o comportamento em
    Windows e Mac;
  - cobrem os bugs já corrigidos: compras da fatura aberta, compras em dólar e página com variável faltando.
  Rodam isolados (base temporária, cofre falso, sem rede). No GitHub Actions, rodam em Windows e Mac antes do
  build, e nenhum executável é gerado se algum falhar.
- Testes de navegador (Playwright, `tests/e2e`): sobem o app de verdade com dados de exemplo e conferem menus,
  gráficos, erros de JavaScript, formulários de titulares, conexões, metas e categorias, e a largura no celular.
- Fluxo de branches: o trabalho vai para a `dev`, e o workflow **Testes** (pytest em Windows e Mac e navegador no
  Linux) roda a cada push e em todo PR. A `main` só recebe merge com o check **Testes ok** passando.
- Lançamento automático: o merge na `main` gera os executáveis e, se a versão de `app/__init__.py` ainda não
  tiver tag, cria a tag `vX.Y.Z` e publica o Release. Sem seção `## [X.Y.Z]` no CHANGELOG, o lançamento para com
  erro.

## [0.11.0] - 2026-09-24

### Adicionado
- Aviso de versão nova: ao abrir e a cada 12 horas, o app consulta o último Release no GitHub e, se houver versão
  mais nova, mostra uma faixa no topo com **Baixar** (o zip do sistema do usuário), **Ver novidades** e
  **Dispensar**. Em Configurações › Atualizações dá para desligar o aviso, ver a última verificação e
  **Verificar agora**. Nenhum dado do usuário é enviado.

## [0.10.0] - 2026-09-24

### Adicionado
- Página de cada categoria de gasto (`/contas/gastos/<categoria>`), aberta ao clicar na categoria em "Gasto por
  categoria, mês a mês" ou em "O que mudou":
  - gasto por mês com a média de 12 meses e projeção do mês corrente;
  - ritmo do mês (acumulado dia a dia contra o mês passado e a média de 3 meses);
  - gasto por dia da semana, estabelecimentos (compras, meses, ticket médio) e maiores compras;
  - observações automáticas (ritmo, tendência, concentração, frequência e ticket);
  - metas que incluem a categoria e todos os lançamentos, com troca de categoria ali mesmo.

- Categorias próprias: criar, excluir e restaurar em Conta e cartão (cartão "Categorias") e na CLI
  (`gastos criar-categoria | excluir-categoria | restaurar-categoria`).
  - Criar é idempotente: o nome é comparado sem acento e sem caixa, então "delivery" e "Delivery" são a mesma.
  - Excluir uma categoria com lançamentos, regras ou metas exige escolher o destino: Outros (padrão), outra
    categoria ou a categoria automática de cada lançamento. Tudo muda numa transação só. Uma meta que fica vazia
    é removida.
  - A exclusão guarda o que foi movido, e "Restaurar" devolve.
  - As categorias padrão não podem ser excluídas.
  - Migração `008_categories`.

- `Tabimoney.exe`: executável de arquivo único, com Python dentro, gerado por `build.bat` (PyInstaller).
  Serve para quem não vai mexer no código.
  - Dois cliques abrem o app; clicar de novo reinicia. O app aberto recebe um pedido de encerramento
    autenticado por token e, se não responder, o processo é finalizado.
  - O servidor roda em segundo plano, sem janela, com log em `%LOCALAPPDATA%\FinancasPessoais\logs`.
  - `Tabimoney.exe cli …` é a mesma linha de comando do `financas.bat`.
  - Pasta da IA em `%USERPROFILE%\Tabimoney` (AGENTS.md, skills, contrato e um `financas.bat` que chama o exe),
    recriada a cada abertura, para usar o Claude Code sem clonar o repositório.
- Versão para Mac (Apple Silicon e Intel): `Tabimoney.app`, com o mesmo comportamento do exe.
  - Chaves no Porta-chaves (Keychain) do macOS e dados em `~/Library/Application Support/Tabimoney`.
  - Reinício ao abrir de novo e erros mostrados numa caixa de diálogo, já que o app abre sem terminal.
  - Pasta da IA em `~/Tabimoney`, com `financas.sh`.
  - `run.command` e `financas.sh` para rodar pelo código.
- GitHub Actions (`executaveis.yml`): gera e testa as versões Windows, Mac Apple Silicon e Mac Intel a cada push
  que mexe no app. Numa tag `vX.Y.Z`, publica o Release com os três zips (app, LEIA-ME e manual).
- Manual de conexões (`Manual-de-conexoes.html`, dentro do zip de distribuição): passo a passo ilustrado para
  criar as chaves do Meu Pluggy e da brapi, colar no app e resolver os erros mais comuns. É um arquivo HTML só,
  com a marca do Tabimoney, que abre offline e pode ser salvo em PDF pelo navegador. As capturas têm os dados
  pessoais cobertos (`packaging/manual/redigir.py`).
- Botão "Encerrar o Tabimoney" no menu lateral, quando o app foi aberto pelo exe ou pelo `run.bat`.

### Alterado
- `run.bat` abre o app como o exe: servidor em segundo plano, e clicar de novo reinicia. O modo antigo, com o
  log na janela, é `python -m app.launch --primeiro-plano`.
- Depois de salvar ou excluir algo (metas, regras, categoria de um lançamento), a página volta na mesma posição
  de rolagem, e o aviso aparece fixo no canto da tela.

### Corrigido
- Cartões lado a lado ficavam desalinhados em todas as páginas: o segundo terminava 16px acima do primeiro,
  por uma margem que só devia valer para cartões empilhados.
- Compras no cartão em moeda estrangeira (ex.: assinaturas em dólar) entravam com o valor em dólar como se fosse
  real. Agora entram pelo valor em reais convertido na data da compra (`amountInAccountCurrency` da Pluggy). O
  valor original aparece embaixo, nas tabelas de lançamentos, e na CLI (`moeda_original`, `valor_original`).
  Migração `007_foreign_currency`. A próxima sincronização corrige os lançamentos antigos.
- Compras no cartão da fatura ainda aberta (`PENDING` no Open Finance) passam a entrar nos gastos, no orçamento
  e no fluxo de caixa. Antes só apareciam depois que a fatura fechava, e o mês corrente ficava subestimado.
  Parcelas futuras continuam de fora até a data delas.

## [0.9.0] - 2026-09-23

### Adicionado
- Metas de gastos por grupo de categorias, com limite mensal e aviso (80% do limite ou ritmo de estouro).
  Inclui meta opcional de gasto total do mês.
- Bloco "Orçamento do mês" no topo de Conta e cartão:
  - quanto já foi gasto e quanto ainda cabe por dia;
  - projeção do mês e situação de cada meta (no ritmo, em risco, estourou);
  - histórico dos últimos 6 meses por meta;
  - categorias ainda sem meta.
- Metas sugeridas pela média dos últimos 3 meses, criadas com um clique quando o usuário ainda não tem metas.
- Recomendações orçamentárias do agente de IA: criar, ajustar ou remover metas e ações de economia, com economia
  estimada. Aparecem em Recomendações e em Conta e cartão, e cada sugestão se aplica com um clique.
- CLI `financas orcamento mostrar | contexto | definir | remover | importar-recomendacoes`.
- Skill `financas-orcamento`; a análise orçamentária entrou no ciclo completo (`financas-ciclo`).
- Versionamento: `app.__version__`, versão no rodapé do menu, `financas --version`, este changelog e
  `docs/versionamento.md`.

### Alterado
- A página Recomendações agora reúne o orçamento do mês e a carteira do trimestre.
- A visão geral mostra o uso do orçamento no card de receitas e despesas.

### Segurança
- Exemplos do código e da documentação deixam de citar empresa e estabelecimentos reais do autor.

## [0.8.0] - 2026-09-23

### Alterado
- Nova identidade visual Tabimoney — finanças sérias (mais ou menos):
  - paleta verde sobre fundo escuro, fonte Inter servida localmente;
  - mascote no menu, ícones do app e do navegador (favicon, ícone da Apple, manifesto);
  - saudação na visão geral.

## [0.7.0] - 2026-09-23

### Adicionado
- `financas atualizar`: backup, Open Finance, cotações, CDI e balanços da CVM em um comando.
- Skill `financas-ciclo`: atualiza os dados, analisa, recomenda e resume a partir de uma frase ("atualize minhas finanças").

## [0.6.0] - 2026-09-23

### Adicionado
- Metas de alocação: reserva de emergência, renda fixa × variável, exposição internacional e plano de aporte
  sem vender.
- Relatórios completos do agente em Markdown, com histórico por trimestre na página de cada ativo e a tela
  Análises. Também para renda fixa, previdência e a carteira toda.
- Recomendações trimestrais: mudanças na carteira atual e carteiras-modelo.
- Skills por tarefa e guias para agentes (`AGENTS.md`, `docs/agente-financeiro.md`, `docs/agentes/`).

## [0.5.0] - 2026-09-23

### Adicionado
- Gasto por categoria mês a mês e "o que mudou", com os lançamentos que puxaram cada variação.
- Recategorização por lançamento e regras "descrição contém X → categoria", mantidas entre sincronizações.
- Fundamentos a partir das demonstrações oficiais da CVM (ITR/DFP): P/L, P/VP, EV/EBITDA, ROE, margens, dívida,
  dividend yield e outros indicadores, com avisos por regras.
- CLI `financas` com saída em JSON para uso por agentes de IA.

## [0.4.0] - 2026-09-23

### Adicionado
- Tela Proventos e CDI: proventos creditados, identificados pelo ativo, e rendimento do saldo em conta pelo CDI
  diário do Banco Central (estimado ou medido entre saldos reais).
- O rendimento do CDI entra como receita no fluxo de caixa.

## [0.3.0] - 2026-09-23

### Adicionado
- Previdência privada (PGBL/VGBL) lançada a partir do extrato, com rentabilidade no período contra o CDI.

## [0.2.0] - 2026-09-23

### Adicionado
- Vários bancos no Meu Pluggy (ex.: Nubank e Itaú), com a instituição detectada pelo código do banco.
- Conciliação de transferências entre contas próprias e de pagamento de fatura.

### Corrigido
- Sinal dos lançamentos de cartão: estornos e pagamentos contavam como despesa.
- Compra de ações classificada como gasto e proventos classificados como "Outros".
- Histórico do patrimônio sem saldo de caixa antes do primeiro saldo conhecido.
- Renda fixa exibida pelo valor líquido de IR no lugar do bruto.

## [0.1.0] - 2026-09-22

### Adicionado
- Primeira versão local: importação de OFX/CSV do Nubank e planilhas da B3.
- Meu Pluggy (Open Finance) e cotações diárias pela brapi.
- Carteira com preço médio e rentabilidade pelo método de cotas.
- Base SQLite local com backup e restauração.

[Não lançado]: https://github.com/Fishcake-Senpai/tabimoney-app/compare/v0.26.0...HEAD
[0.26.0]: https://github.com/Fishcake-Senpai/tabimoney-app/compare/v0.25.0...v0.26.0
[0.25.0]: https://github.com/Fishcake-Senpai/tabimoney-app/compare/v0.24.0...v0.25.0
[0.24.0]: https://github.com/Fishcake-Senpai/tabimoney-app/compare/v0.23.2...v0.24.0
[0.23.2]: https://github.com/Fishcake-Senpai/tabimoney-app/compare/v0.23.1...v0.23.2
[0.23.1]: https://github.com/Fishcake-Senpai/tabimoney-app/compare/v0.23.0...v0.23.1
[0.23.0]: https://github.com/Fishcake-Senpai/tabimoney-app/compare/v0.22.0...v0.23.0
[0.22.0]: https://github.com/Fishcake-Senpai/tabimoney-app/compare/v0.21.0...v0.22.0
[0.21.0]: https://github.com/Fishcake-Senpai/tabimoney-app/compare/v0.20.0...v0.21.0
[0.20.0]: https://github.com/Fishcake-Senpai/tabimoney-app/compare/v0.19.0...v0.20.0
[0.19.0]: https://github.com/Fishcake-Senpai/tabimoney-app/compare/v0.18.0...v0.19.0
[0.18.0]: https://github.com/Fishcake-Senpai/tabimoney-app/compare/v0.17.0...v0.18.0
[0.17.0]: https://github.com/Fishcake-Senpai/tabimoney-app/compare/v0.16.0...v0.17.0
[0.16.0]: https://github.com/Fishcake-Senpai/tabimoney-app/compare/v0.15.0...v0.16.0
[0.15.0]: https://github.com/Fishcake-Senpai/tabimoney-app/compare/v0.13.0...v0.15.0
[0.13.0]: https://github.com/Fishcake-Senpai/tabimoney-app/compare/v0.12.0...v0.13.0
[0.12.0]: https://github.com/Fishcake-Senpai/tabimoney-app/compare/v0.11.0...v0.12.0
[0.11.0]: https://github.com/Fishcake-Senpai/tabimoney-app/compare/v0.10.0...v0.11.0
[0.10.0]: https://github.com/Fishcake-Senpai/tabimoney-app/releases/tag/v0.10.0
[0.9.0]: https://github.com/Fishcake-Senpai/tabimoney-app/compare/v0.8.0...v0.9.0
[0.8.0]: https://github.com/Fishcake-Senpai/tabimoney-app/compare/v0.7.0...v0.8.0
[0.7.0]: https://github.com/Fishcake-Senpai/tabimoney-app/compare/v0.6.0...v0.7.0
[0.6.0]: https://github.com/Fishcake-Senpai/tabimoney-app/compare/v0.5.0...v0.6.0
[0.5.0]: https://github.com/Fishcake-Senpai/tabimoney-app/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/Fishcake-Senpai/tabimoney-app/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/Fishcake-Senpai/tabimoney-app/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/Fishcake-Senpai/tabimoney-app/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/Fishcake-Senpai/tabimoney-app/releases/tag/v0.1.0
