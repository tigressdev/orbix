# O que eu faria hoje (30/11/2026) nas compras da viagem

Base: 5.303 cartões do Google Flights (mercado BR, USD, 1 adulto, só ida), incluindo a 5ª rodada lida hoje
(`data/quotes/browser_quotes_2026-11-30_usd_refresh5.txt`, China → Moscou). **Todos são SEARCH_CARD**: nenhum preço foi visto no checkout,
nenhuma mala despachada é conhecida. Por isso o motor não emite nenhum BUY_CANDIDATE, e este documento também não: cada "comprar" abaixo
é condicionado a uma validação no checkout que só você pode fazer. Preços em USD como aparecem no cartão; conversões citam a taxa usada.

## Resumo

| Trecho | Decisão hoje | Por quê (evidência) |
|---|---|---|
| **Madri → Pequim** | **Validar hoje o Etihad de 16 ou 17/fev (USD 429)**; comprar se o total com 1 mala despachada ficar ≤ USD 450 | É USD 124–303 mais barato que qualquer opção de 12–14/fev lida hoje, mesmo produto (1 conexão, 16 h) |
| Escala na Europa | Não comprar | Só faz sentido saindo 12–13/fev; as combinações via Istambul (IST→PEK USD 356) foram lidas em 13–16/11 e estão vencidas |
| **China → Moscou** | Não comprar ainda; **planejar a saída por Xangai** | Saída por Pequim subiu hoje (Qatar USD 357 → 585); Xangai estável e com novo piso (USD 337) |
| Moscou → Madri | Não comprar; sem urgência | Pegasus VKO→MAD (bilhete único) USD 238–240, plano em 3 leituras de 11/11 a 30/11 |

## 1. Madri → Pequim (o maior gasto)

Leituras de hoje (30/11), menor cartão confiável por data de voo:

| Voo | Preço | Produto | Histórico do mesmo voo |
|---|---|---|---|
| 12/fev | USD 732 | Iberia + China Southern, 1 conexão, 15 h | — |
| 13/fev | USD 553 | Brussels + Air China, 1 conexão, 15 h | 685 (16/11) → 508 (28/11) → **553** |
| 14/fev | USD 571 | Hainan, 1 conexão (7 h em Chongqing), 21 h | só hoje |
| 14/fev | USD 664 | Hainan, 1 conexão, 17 h | 578 (14/11) → 574 (28/11) → **664** |
| 16, 17, 18, 19/fev | **USD 429** | Etihad, 1 conexão (Abu Dhabi), 16 h | só hoje (primeira leitura dessas datas) |
| 20/fev | USD 397 | Sichuan, 1 conexão, 20 h | só hoje |

**Correção importante:** o "mínimo histórico de USD 372" de 14/fev (base do limiar de recuperação de USD 391) era **outro produto**:
Hainan com 2 conexões, 29 h e 9 h de espera em Haikou (`browser_quotes_2026-11-28_usd_refresh.txt:283`). O mesmo voo de 1 conexão/17 h
nunca custou menos que USD 574. O motor agora sinaliza isso (`FARE_NOT_COMPARABLE`) e mostra a trilha do mesmo voo. Não use 372/391 como alvo.

**O que eu faria:** sair de Madri em 16 ou 17/fev. Encaixa no calendário (12–17/fev é período de trabalho remoto, férias a partir de 18/fev;
cabe em Madri) e economiza USD 124 contra o melhor de 13/fev e USD 303 contra 12/fev. Hoje mesmo:
1. Abrir o Etihad MAD→PEK de 16/fev (e 17/fev como reserva) no site da Etihad e no "booking options" do Google Flights.
2. Confirmar: mala despachada incluída (hoje **UNKNOWN**), preço total final, moeda de cobrança e país do merchant (define IOF), regras de remarcação.
3. Conferir as exigências de trânsito em Abu Dhabi para o seu passaporte (não verificado aqui).
4. Comprar só se o total com 1 mala ≤ **USD 450** (limiar revisável; é o cartão de hoje + ~5%).

Ressalvas: é uma única leitura dessas datas (sinal do motor: INSUFFICIENT_EVIDENCE, confiança baixa). Se o checkout mostrar outro preço ou
mala paga, o ganho pode encolher; 13/fev a USD 553 continua sendo a melhor opção dentro de 12–14/fev.

**Pagamento (estimativa, nada executado):** o lote Revolut tem **USD 359,32**, não cobre USD 429. Usar o lote + completar USD 69,68 à taxa de
reposição observada (5,5661) ≈ **BRL 2.387,86**. ARQ ≈ BRL 2.421,53 (VET 5,6446 de 29/11), Wise ≈ BRL 2.483,36. Cartão Bradesco: spread
desconhecido → custo **UNKNOWN**. (O otimizador antes tratava o lote como ilimitado; corrigido hoje, flag `LOT_INSUFFICIENT`.)

## 2. Escala na Europa (Budapeste, Viena, Praga, Istambul)

Os trechos curtos são baratos e lidos hoje (MAD→VIE Ryanair USD 39–48, MAD→PRG USD 44–67, MAD→BEG Air Serbia USD 89–100, sem mala de mão
nas low-cost). O gargalo é o segundo trecho até Pequim: IST→PEK USD 356–458 e BUD/VIE→PEK USD 436–598 foram lidos entre 13 e 16/11
(vencidos pela regra de 7 dias). A melhor combinação do Pareto (MAD→SAW 12/fev + IST→PEK 15/fev, USD 482 em voos) depende desses cartões velhos
e de 3 noites em Istambul (hospedagem ESTIMADA). **Não comprar.** Se a escala for prioridade afetiva, reler IST→PEK e BUD→PEK de 15–17/fev antes.

## 3. China → Moscou

Leituras de hoje vs 28/11:

| Saída | 28/11 | Hoje | Leitura |
|---|---|---|---|
| Pequim 10/mar | Qatar USD 357 (18 h) | Qatar **USD 585**; diretos USD 451–480; 1 conexão longa USD 412 (33 h) | alta forte |
| Pequim 12/mar | Qatar USD 355 | Qatar **USD 579**; China Southern via Urumqi USD 375 (15 h) | alta |
| Xangai 12/mar | China Southern USD 367 (13,5 h) | **mesmo voo USD 367**; Hongqiao via Urumqi **USD 337** (15 h) | estável, novo piso |

**O que eu faria:** desenhar a China para sair por Xangai (bate com Pequim → Xangai do roteiro). Não comprar até fixar as datas internas e o
número de noites em Moscou; alvo inicial ≤ USD 370 para 1 conexão ≤ 16 h. Se a saída tiver de ser Pequim, decidir logo: duas leituras seguidas
mostram alta.

## 4. Moscou → Madri

Pegasus VKO→MAD (bilhete único via Sabiha, conexão protegida): USD 240 → 239 → 238 entre 11/11 e 30/11, o mesmo voo. Alternativa em dois
bilhetes (VKO→IST USD 124–131 + IST/SAW→MAD USD 96–128) não economiza o bastante para justificar a conexão desprotegida; a Pegasus básica
**não inclui mala de mão** (custo da mala UNKNOWN). Sem urgência: comprar quando as datas de Moscou estiverem fixas, nunca em 14/mar, com
chegada a Madri com folga antes do CA897 (25/mar 22:30).

## O que fica pendente (você)

1. Validar o Etihad 16/17-fev no checkout (mala, total, moeda, merchant) — a única ação com prazo hoje.
2. Decidir: saída da China por Xangai? Quantas noites em Moscou?
3. A divergência Air China (BRL 3.311,19 cobrado vs 3.209,80 no e-ticket, diferença BRL 101,39) segue **UNRESOLVED**: precisa da fatura
   Trip.com com o detalhamento do pagamento.

Gerado com `flightintel.intel` (séries por rota×data, checagem de comparabilidade do produto, Pareto dos dois corredores, rotas de pagamento).
