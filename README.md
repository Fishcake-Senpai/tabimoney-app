<p align="center">
  <img src="app/static/brand/icone.svg" width="96" alt="Logo do Tabimoney">
</p>

<h1 align="center">Tabimoney</h1>

<p align="center">
  <strong>Saiba quanto você tem, para onde foi e quanto ainda dá para gastar.</strong><br>
  Bancos, cartões, investimentos, bens e imposto de renda em um só lugar, no seu computador.<br>
  Gratuito, de código aberto e sem telemetria.
</p>

<p align="center">
  <a href="https://github.com/Fishcake-Senpai/tabimoney-app/releases/latest">
    <img alt="Baixar para Windows ou macOS" src="https://img.shields.io/badge/Baixar-Windows%20%7C%20macOS-0E5C3F?style=for-the-badge">
  </a>
  <a href="docs/README.md">
    <img alt="Ler a documentação" src="https://img.shields.io/badge/Documenta%C3%A7%C3%A3o-3B4540?style=for-the-badge">
  </a>
</p>

<p align="center">
  <a href="https://github.com/Fishcake-Senpai/tabimoney-app/releases"><img alt="Última versão" src="https://img.shields.io/github/v/release/Fishcake-Senpai/tabimoney-app?color=0E5C3F&label=vers%C3%A3o"></a>
  <a href="https://github.com/Fishcake-Senpai/tabimoney-app/actions/workflows/testes.yml"><img alt="Testes" src="https://github.com/Fishcake-Senpai/tabimoney-app/actions/workflows/testes.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="Licença Apache 2.0" src="https://img.shields.io/badge/Licen%C3%A7a-Apache%202.0-0E5C3F"></a>
</p>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/imagens/inicio-escuro.png">
  <img alt="Início do Tabimoney: quanto você tem, a evolução do patrimônio, saldo livre até o salário, gastos do mês e bens" src="docs/imagens/inicio.png">
</picture>

<p align="center"><sub>Todas as imagens usam a demonstração, com dados fictícios. Ela vem no app, para você testar antes de conectar qualquer banco.</sub></p>

## Por que o Tabimoney

O app do banco mostra só aquele banco. A planilha mostra tudo, desde que você a preencha. O Tabimoney busca
extratos, faturas e carteira sozinho, soma seus bens e estima o imposto do ano. Cada tela abre com uma frase que
responde à pergunta principal; os números vêm depois.

- **Tudo junto.** Os bancos sincronizam uma vez por dia pelo Open Finance. Se preferir, importe arquivos do Nubank,
  da B3, OFX ou CSV.
- **Só seu.** Não existe login nem servidor do Tabimoney. A base fica criptografada no seu computador.
- **Com a sua IA, se quiser.** Claude, Codex, Cursor e outros agentes leem seus números e corrigem categorias. Toda
  correção pode ser desfeita.

## Quanto ainda posso gastar?

**Próximos dias** mostra quanto do saldo está livre até o próximo salário, já descontando faturas, parcelas, contas
fixas e DARF. Se uma assinatura subir de preço, o app avisa e diz quanto ela custa a mais por ano.

![Próximos dias: saldo livre até o salário, previsão dia a dia e assinatura que subiu de preço](docs/imagens/proximos-dias.png)

## Para onde foi o dinheiro?

Gastos por categoria, comparação com a média e metas com projeção do mês. Transferências entre as suas contas e
pagamentos de fatura não contam como gasto. Pagou o jantar e os amigos devolveram a parte deles? Ligue o Pix à compra e
só a sua parte conta.

![Gastos do mês por categoria, com orçamento, receitas e despesas e o que mudou](docs/imagens/gastos.png)

## Onde colocar o próximo aporte?

Ações, FIIs, ETFs, renda fixa, previdência e caixinhas em uma carteira só, com preço médio, proventos e rentabilidade
comparada ao CDI e ao Ibovespa. Você define as metas e o app calcula onde o próximo aporte faz mais diferença, sem
precisar vender nada.

![Investimentos: total, rentabilidade contra o CDI, metas e próximo aporte](docs/imagens/investimentos.png)

## O que precisa de mim hoje?

**Revisar** junta tudo em uma lista, com o que tem prazo primeiro: autorização do banco vencendo, DARF, conta atrasada,
meta em risco. Cada item vem com o botão que leva à solução.

![Revisar: itens com prazo e para conferir, cada um com o seu botão](docs/imagens/revisar.png)

## E tem mais

| | |
|---|---|
| **Impostos** | Estimativa do ano, modelo completo ou simplificado, limite do PGBL, imposto da bolsa, deduções e um roteiro da declaração. |
| **Bens** | Imóveis e veículos no patrimônio, com IPTU, IPVA e seguro. A sua IA pode pesquisar o valor de mercado e gravar um laudo. |
| **Busca geral** | `Ctrl+K` (`⌘K` no Mac) acha telas, lançamentos, ativos, contas fixas e bens. A busca roda no seu computador. |
| **Fundamentos** | Balanços direto da CVM, indicadores e avisos sobre as empresas da sua carteira. |
| **Gestão a dois** | As contas do casal juntas ou por pessoa. O Pix entre vocês não vira receita nem despesa. |
| **Backup** | Cópia automática toda semana. Com uma senha, ela abre em outro computador e leva os comprovantes. |

| Impostos | Bens |
|---|---|
| ![Estimativa do imposto de renda do ano](docs/imagens/imposto-de-renda.png) | ![Imóvel e veículo com valor de mercado, custos e laudo](docs/imagens/bens.png) |

## Comece em um minuto

1. **Baixe** o zip do seu sistema na página de
   [Releases](https://github.com/Fishcake-Senpai/tabimoney-app/releases/latest). Serve para Windows 10 e 11 e para
   macOS 11 ou mais novo, sem instalar Python.
2. **Abra** o `Tabimoney.exe` no Windows, depois de extrair o zip, ou arraste o `Tabimoney.app` para Aplicativos no Mac.
   Ele abre no navegador.
3. **Explore** em **Ver demonstração**, com todas as telas preenchidas. Quando quiser, conecte seus bancos.

Na primeira vez, o Windows ou o macOS pede uma confirmação extra, porque o app não tem assinatura digital paga. O
[guia de instalação](docs/guia/instalacao.md) mostra como liberar. Conectar os bancos leva de 15 a 20 minutos, uma vez
só, com o manual ilustrado que vem no zip.

## Seus dados são seus

O Tabimoney não tem servidor central. A base e os backups novos são criptografados com SQLCipher e ficam na sua pasta
de usuário. As chaves ficam no Gerenciador de Credenciais do Windows ou no Porta-chaves do Mac, e o app só aceita
conexões do próprio computador.

A internet serve para sincronizar os bancos que você autorizou, buscar cotações e dados públicos e verificar se há
versão nova. Se você conectar uma IA, o que ela consultar vai para o provedor dela. A página de
[Privacidade](docs/privacidade.md) lista cada destino e o que é enviado.

## Converse com as suas finanças

Em **Configurações › Conectar à IA**, ligue o Claude Desktop, Claude Code, Codex, Cursor, VS Code ou Gemini CLI e peça:

> “Revise meus gastos do mês.”
>
> “Onde devo aportar?”
>
> “Quanto vale meu apartamento hoje?”

O agente usa o servidor [MCP](https://modelcontextprotocol.io) que vem no app. Antes da primeira mudança de cada
conversa, o Tabimoney faz um backup. Veja [IA e MCP](docs/guia/ia.md).

## Perguntas frequentes

**É grátis mesmo?** Sim. O app é gratuito e o código é aberto, sob a licença Apache 2.0.

**O Tabimoney vê a senha do meu banco?** Não. A autorização é dada no Open Finance, pelo Meu Pluggy, e o app recebe só
os dados que você liberou.

**Preciso conectar meus bancos?** Não. Dá para usar só com arquivos importados e lançamentos feitos à mão.

**Funciona sem internet?** Sim. Só sincronizar, atualizar cotações e buscar versão nova precisam de conexão.

**Abre no celular?** Não. Por segurança, o app só responde no computador em que está instalado.

**E se eu trocar de computador?** Crie a senha do backup, baixe a cópia e restaure no computador novo.

## Documentação

| Para usar | Para integrar | Para desenvolver |
|---|---|---|
| [Instalação e atualização](docs/guia/instalacao.md) | [IA e MCP](docs/guia/ia.md) | [Desenvolvimento](docs/desenvolvimento.md) |
| [Primeiros passos](docs/guia/primeiros-passos.md) | [Contrato com agentes](docs/agente-financeiro.md) | [Versionamento](docs/versionamento.md) |
| [Conexões e importação](docs/guia/conexoes-e-importacao.md) | [Modelos de relatório](docs/agentes/modelo-relatorio-tese.md) | [Estrutura do projeto](docs/desenvolvimento.md#estrutura) |
| [Gastos e orçamento](docs/guia/gastos.md) | [Exemplos JSON](docs/agentes/exemplos/) | [Testes](docs/desenvolvimento.md#testes) |
| [Investimentos](docs/guia/investimentos.md) |  |  |
| [Bens](docs/guia/bens.md) |  |  |
| [Imposto de renda](docs/guia/imposto-de-renda.md) |  |  |
| [Privacidade](docs/privacidade.md) |  |  |

O índice completo, com o que cada documento cobre, está em [docs/README.md](docs/README.md).

## Contribuindo

Sugestões, correções e ideias são bem-vindas: abra uma issue ou envie um pull request para a branch `dev`. Antes de
mexer no código, leia [Desenvolvimento](docs/desenvolvimento.md), que explica como rodar, testar e manter a demo.

## Versões

O Tabimoney está em desenvolvimento ativo (`0.x`). A versão instalada aparece no rodapé do menu e em
`financas --version`. O que mudou em cada versão está no [CHANGELOG](CHANGELOG.md); as regras de lançamento e
publicação, em [Versionamento](docs/versionamento.md).

## Licença

O código é distribuído sob a [Licença Apache 2.0](LICENSE). As fontes Inter e Bricolage Grotesque
seguem a SIL Open Font License (licenças em `app/static/fonts/`). O nome e o logo Tabimoney (`app/static/brand/`)
não entram na licença do código: em um fork ou versão modificada, use outro nome e outra marca.
