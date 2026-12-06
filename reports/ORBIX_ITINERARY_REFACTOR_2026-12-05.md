# ORBIX 3 — itinerário como fonte de verdade (2026-12-05)

Branch `feature/orbix-itinerary-2027` (criada a partir de `data/quotes-2026-11-28`). **Nada commitado nem mergeado.**
O trabalho não commitado que já existia na branch de dados (CA720 HU, gateways, pulse, 190 linhas novas no log de observações)
veio junto, intocado; ver "Antes de commitar".

## O que mudou
| Área | Mudança | Arquivos |
|---|---|---|
| Manifesto | Manifesto do usuário + IDs estáveis (S/F/T/X/H), âncoras compradas, traslados, hotel de Fenghuang detalhado (`H_FENGHUANG_01`), restrições críticas, margens, perfis porta-a-porta, nomes pt/ru | `config/itinerary/china_russia_2027.json` |
| Motor | Pacote novo: validação, normalização de preço, janela de trem, saldo de pagamentos, voo×trem, rastreamento, migração, API | `src/flightintel/itinerary/*` |
| Agendamento | `planner.active_jobs` (manifesto) substitui `stages[]` em `trip.py run/plan/urls` e na fila do coletor; filtro de excluídos em `planner.expand` e na fila (inclusive pedidos manuais) | `planner.py`, `cli.py`, `tools/fare_collector.py` |
| Config | Migração aplicada: `tracking_source`; CTU/TFU removidos de 5 estágios (2 desativados, não apagados); Chengdu fora do wishlist; `master_plan.superseded_by`; aeroportos NKG/DYG; cidades NANJING/ZHANGJIAJIE | `config/trip.json`, `airports.json`, `cities.json` |
| API | `GET /api/intel/itinerary` | `webapp.py`, `intel/api.py` |
| Frontend | Página **Itinerary** (`/itinerary`): decisões priorizadas, mapa esquemático, dia a dia com status, histórico de preços com alvo, hotéis/pagador/saldo, janelas de trem, voo×trem; EN/PT/RU. Journey aponta para ela; plano antigo recolhido como "superseded" | `frontend/src/features/itinerary/*`, `services/api/itinerary.ts`, `App.tsx`, `AppShell.tsx`, `JourneyPage.tsx` |
| CI | `daily.yml` roda `itinerary validate` + `itinerary audit` antes de coletar | `.github/workflows/daily.yml` |
| Testes | 39 testes novos; 2 testes antigos trocaram Chengdu (agora excluído) por Xi'an; a fila legada é testada sem `tracking_source` | `tests/test_itinerary_manifest.py`, `tests/test_discovery.py` |
| Docs | Modelo, tipos de preço, janela de trem, pagamentos, comandos, migração e rollback | `docs/ITINERARY_MANIFEST.md`, `CLAUDE.md` |

## Validação executada
- `python -m unittest discover -s tests`: **264 OK** (225 anteriores + 39 novos). Linha de base antes de mexer: 225 OK.
- `npx tsc -b --noEmit`: sem erros. `npx vitest run`: **33 OK**. Playwright (e2e) **não** rodado.
- `trip.py itinerary validate`: 0 erros, 7 lacunas, 13 não verificáveis (horários ainda não escolhidos), 1 info.
- `trip.py itinerary audit`: 0 violações em 9 fontes (buscas ativas, grid legado, wishlist, pulse.json, trens, hotéis, fila do coletor, 2 workflows).
- Preview: página conferida no navegador (desktop, mobile 375 px, RU); console sem erros após corrigir chaves duplicadas do gráfico.
- Histórico preservado: SHA-256 de `price_observations.jsonl` (`67b264…`, 251 linhas), `quotes.sqlite` (5.036 ofertas / 538 buscas),
  `deploy/quotes.sqlite` e `reference_fx.json` idênticos antes e depois; gravados em `trip.json → migrations[]`.
  F03 liga 53 leituras numéricas do CA720 (14 e 15/fev) do log; nenhuma é apresentada como disponibilidade ao vivo.

## Buscas ativas hoje (10)
F03 BUD→PEK/PKX 14 e 15/fev · F04 NKG→DYG 22/fev · F05 SZX→PVG/SHA 08/mar · F06 PVG/SHA→Moscou 16/mar · F07 Moscou→MAD 20–24/mar.
Trens T01–T07: todos `not_yet_on_sale`; vendas abrem de 05/fev (T01) a 22/fev (T07).

## Saldo de hotéis (câmbio de referência de 04/12)
- Reservado: Helen pagou/agendou EUR 108,35 (Anjia 85,01 + Shiguang BRL 143,81 ≈ 23,34) → **Dmitriy deve EUR 54,18 a Helen**.
- Projetado (com Bolanting 77 D, Fenghuang 75 H, Elaine 89 D): Helen 183,35 × Dmitriy 166,00 → Dmitriy deve EUR 8,68.
  **Incompleto**: Yangshuo e Shenzhen sem preço; Hotel National sem pagador.

## Inconsistências e dependências não resolvidas
1. **Pequim × CA720.** Manifesto: chegada 15/fev, 4 noites. Anjia: 16–19/fev. Se F03 voar 14/fev, a noite de 15/fev fica sem hotel;
   se voar 15/fev, Pequim tem 3 noites e Budapeste 3 (falta 1 noite em Budapeste).
2. **Número de viajantes.** Manifesto diz 2 em toda a viagem; `procurement.json` e o plano antigo dizem que CA720 e Budapeste são só da Helen.
   O alvo de USD 550 é por pessoa; o custo do grupo depende de Dmitriy estar ou não no CA720.
3. **Moscou.** Plano antigo: hospedada de 16 a ~22/mar, custo zero. Manifesto: 16–20/mar sem `hosted` → 16, 17 e 18/mar aparecem sem hotel.
   Confirmar se continua hospedada.
4. **Madri no fim.** As noites entre a chegada do F07 (20–24/mar) e o CA897 (25/mar 22:30) não estão no manifesto. A noite de 11/fev (EXC-001) também não.
5. **Hotéis sem registro**: Budapeste (`HOTEL-BUD` em aberto em `procurement.json`), Zhangjiajie, Furong, Xangai (8 noites; pagador não acordado).
6. **Hotel National** sem pagador. **Shiguang**: reserva confirmada, status de pagamento desconhecido.
7. **Fenghuang**: pedido "River View with Balcony" × quarto "Queen Room With View" (com vista para o rio e varanda); pré-pagamento,
   cancelamento só em 30 min e fumar permitido no estabelecimento.
8. **T04 D3969** não verificado; X01 (Guilin North→Yangshuo ~90 min) é estimativa.
9. **F05 × T07**: duração porta-a-porta é estimativa (voo ~6h40, trem ~9h05); sem preço de nenhum dos dois → sem recomendação.
10. **F04 USD 140** sem data de observação → tratado como referência histórica.
11. **Janela de trem**: assumido T−14 (15 dias contando hoje). Picos do Ano Novo Chinês/Lanternas não são modelados.
12. **Gráfico do CA720** mistura famílias tarifárias do airchina.hu (leituras ~USD 1.250); ainda não há separação por cabine.
13. **Fora do manifesto, mas ainda ativos**: `procurement.json`, Concierge e Pulse leem o plano antigo (ex.: Pulse SVO-MAD com referência 23/mar,
    dentro da janela de F07). Explore/cities/gateways mantêm Hong Kong/Chengdu como catálogo/histórico, sem buscas.
14. **Navegação mobile**: Itinerary substituiu Atlas na barra inferior (5 itens); Atlas segue no menu do desktop.

## Antes de commitar
- Separar o trabalho não commitado da branch de dados (log de observações +190, CA720 HU, gateways, pulse) do refactor: dois commits.
- Decidir os itens 1–4 acima: eles mudam datas/noites do manifesto e precisam da sua aprovação (âncoras só mudam com aprovação).
