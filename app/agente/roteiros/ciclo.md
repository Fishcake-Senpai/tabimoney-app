---
titulo: Ciclo completo
descricao: Atualiza os dados, analisa todos os ativos, monta as recomendações de carteira e de orçamento, confere metas e gastos e entrega um resumo, de ponta a ponta.
---

# Ciclo completo

Execute as etapas em ordem, sem pedir confirmação entre elas. **Não altere metas nem crie regras de categoria
neste ciclo**: isso só acontece com pedido explícito. A única pergunta permitida é a do perfil (etapa 0), e só
quando ele falta ou venceu.

## 0. Perfil do investidor

Chame `perfil_investidor`. Se `configurado` for `false` ou `vencido` for `true`, faça as duas perguntas do roteiro
`analise-ativo` (passo 0), espere a resposta e grave com `perfil_definir`. Com horizonte `menos-de-5`, pule as
etapas 3 e 4 (renda variável) e diga por quê no resumo.

## 1. Atualizar os dados

Chame `atualizar_dados`. Ele faz backup, sincroniza o Open Finance, as cotações e o CDI e baixa os balanços da
CVM. Se devolver `tarefa_id`, acompanhe com `tarefa_status` até `situacao` ser `concluida`. Se uma etapa falhar
(ex.: Open Finance sem credenciais), anote para o resumo e siga com os dados que existem.

## 2. Fotografia

Chame `carteira_contexto`. Para cada ativo, veja se `ultima_analise.period` já corresponde ao trimestre de
`ultimo_balanco` (`2026-06-30` → `2T26`).

- **Já analisado:** só refaça se há aviso novo em `avisos` ou fato relevante. Oscilação de preço não é motivo.
- **Não analisado ou desatualizado:** entra na etapa 3.

## 3. Teses e acompanhamento

Siga o roteiro `analise-trimestral` para os ativos pendentes: ações, FIIs, ETFs, os títulos de renda fixa
relevantes e a previdência. Ativo sem tese de longo prazo (ou com tese vencida ou quebrada) passa antes pelo
roteiro `analise-ativo`, no máximo 3 por ciclo, pelos de maior peso; os outros ficam listados no resumo. Grave com
`analise_importar`. Com mais de 8 ativos pendentes, grave em lotes de até 5.

## 4. Recomendações

Se foi gravada ao menos uma análise nova, ou se não existe recomendação para o trimestre atual, siga o roteiro
`recomendacoes` e grave com `recomendacoes_importar`.

## 5. Metas de alocação (só leitura)

Chame `metas_mostrar`. Se `configurado` for `false`, avise que o plano de aporte depende de definir as metas na
aba **Metas**.

## 6. Orçamento e gastos

Siga o roteiro `orcamento` para o mês corrente, ou para o mês anterior se estiver nos primeiros 5 dias. Grave com
`orcamento_importar_recomendacoes`. Se o usuário não tiver metas de gastos, recomende `criar` a partir de
`metas_sugeridas_pela_media`. Categorias claramente erradas entram só como sugestão; a correção é o roteiro
`gastos`, com o usuário.

## 6b. Imposto de renda (só leitura)

Chame `ir_contexto`. Avise se houver `aviso_regras` (regras do IR desatualizadas: atualizar o app), DARF da bolsa
vencendo (`bolsa.darfs`) e pendências da bolsa. De outubro a dezembro, diga quanto falta de PGBL e a economia
(`estimativa.previdencia`). De março a maio, ofereça o roteiro `imposto-renda` para a declaração. Gravar fontes,
deduções e aportes é com o usuário, pelo roteiro `imposto-renda`.

## 6c. Patrimônio físico (só leitura)

Chame `patrimonio_contexto`. Se houver imóveis ou veículos cadastrados com última avaliação há mais de 6 meses (ou sem
avaliação da IA), avise no resumo e ofereça rodar o roteiro `patrimonio` para atualizar FIPE/comparáveis e estimativas
de IPTU/IPVA/seguro.

## 7. Resumo ao usuário

Uma mensagem curta, nesta ordem:

1. **Dados:** o que foi atualizado e o que falhou.
2. **Carteira:** o horizonte e o objetivo do perfil e uma tabela ativo → papel (núcleo, complementar, evitar) →
   nota → tese de pé ou quebrada → preço. As teses que ficaram para o próximo ciclo.
3. **Avisos que pedem atenção:** no máximo 5.
4. **Recomendações do trimestre:** 3 a 5 bullets.
5. **Próximo aporte:** para onde vai, segundo as metas.
6. **Orçamento:** gasto × metas no mês, as 3 principais sugestões e a economia estimada.
7. **IR:** DARF a pagar, PGBL que falta (no fim do ano) ou a declaração (março a maio), se houver.
8. **Onde ver:** Revisar, página de cada ativo, Investimentos › Metas e Gastos › Planejamento.
