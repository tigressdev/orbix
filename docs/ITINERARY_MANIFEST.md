# Manifesto de itinerário (ORBIX 3 · schema 2.0)

`config/itinerary/china_russia_2027.json` é a **fonte de verdade** do rastreamento ativo (desde 2026-12-05; schema 2.0 desde 2026-12-06,
`itinerary_locked`). `config/trip.json → tracking_source` aponta para ele. O motor fica em `src/flightintel/itinerary/`.

## Três arquivos
| Arquivo | Quem escreve | O que é |
|---|---|---|
| `china_russia_2027.json` | Helen (gerado fora do repo) | manifesto canônico v2, guardado **byte a byte**; nunca editado pelo código |
| `china_russia_2027.repo.json` | repo | overlay: o que o manifesto não traz e o repo precisa (horários das âncoras, `connects`, `history_products`, traslados extras, restrições críticas, buffers, perfis de modo, waypoints, mapa de imagens e textos alternativos) |
| `archive/china_russia_2027.v1-2026-12-05.json` | — | manifesto v1, histórico |
| `archive/china_russia_2027.v2-2026-12-06.json` | — | manifesto v2 de 2026-12-06, substituído pelo do kit de 2026-12-07 (histórico) |
| `journey_daily.pt_ru.json` | Helen (kit 2026-12-07) | agenda diária recomendada, 42 dias (12/fev–25/mar), PT/RU; recomendação, nunca reserva nem entrada do agendador (`manifest.load_journey`) |
| `financial_snapshot.json` | Helen (kit 2026-12-07) | cópia do `financial_ledger.snapshot` do manifesto; referência, o motor recalcula e confere |

`manifest.load()` junta v2 + overlay no modelo interno (o v1 em dict ainda é aceito). IDs estáveis:
estadias `S01`…`S12` (Madri, chegada desconhecida), voos `F01`–`F08` (F01/F02/F08 comprados; F03–F07 rastreados), trens `T01`–`T07`,
traslados `X01`/`X02` (do manifesto) e `X03`/`X04` (overlay; eram X02/X03 no rascunho v1), hotéis `H_<CIDADE>_NN` ou `H_<CIDADE>_<NOME>`
(ex.: `H_MOSCOW_NATIONAL`; `H_MOSCOW_01` agora é a hospedagem privada 16–19/mar). IDs nunca são reaproveitados.

Histórico de preços **não** vive no manifesto: `history_products` (overlay) liga o trecho a prefixos de produto do log
`data/observations/price_observations.jsonl` (append-only). Ex.: F03 → `CA720 BUD-PEK 2027-02-14|15`.

## Módulos
| Módulo | Responsabilidade |
|---|---|
| `manifest.py` | carga v2 + overlay, IDs, viajantes por trecho, `hotels` unificado com a estadia derivada, detector de destino excluído |
| `validate.py` | continuidade (chegada desconhecida = `unverified`), noites, ligação, check-in/out, hóspedes, hotel indefinido, restrições críticas, cenários de Pequim, contingências C01–C04 (derivadas, nunca aplicadas), conferência do ledger com `financial_ledger.snapshot` (e `current_projection_eur` no v2 antigo) |
| `pricing.py` | tipos de preço; `planned` do manifesto vira `observed`/`historical_reference` com `declared_kind` preservado; `apply_offer` nunca altera reserva confirmada |
| `rail.py` | janela de venda, modos `reference_only` → `availability_tracking`, amostra por data de referência |
| `ledger.py` | quatro visões de saldo, pagamentos diferidos, custos solo, presentes |
| `assets.py` | resolve o registro de imagens para estadias e hotéis; `check()` acusa caminho quebrado |
| `compare.py` | voo × trem porta-a-porta |
| `tracking.py` | buscas ativas a partir do manifesto, filtro de excluídos, auditoria |
| `view.py` | payload de `/api/intel/itinerary` e da versão para compartilhar `/api/intel/itinerary/share` (lista branca de campos) |
| `migrate.py` | migração idempotente da configuração |

## Tipos de preço (nunca promovidos entre si)
`observed` · `historical_reference` (mais de 7 dias ou sem data) · `estimated` · `target` · `confirmed_booking` · `actual_payment`.
Só `confirmed_booking` tem `live_availability = true`. Componente desconhecido torna o preço `lower_bound` — nunca zero.

## Trem
Bilhete para o dia T abre em T − 14. Estados: `not_yet_on_sale`, `unknown_until_verified`, `on_sale`, `limited`, `sold_out`, `departed`.
Antes da abertura o trecho fica em `reference_only`: `sample_date` = mesmo dia da semana, dentro do que já está à venda
(`user_reported_visible_through`), e as amostras vão para `data/rail/reference_samples.jsonl` (append-only, `trip.py itinerary rail <arquivo>`).
A disponibilidade da amostra **nunca** é copiada para a data-alvo. Depois da abertura: `availability_tracking`.
`sold_out` só com observação explícita feita após a abertura.

## Pagamentos (quatro visões, separadas)
| Visão | Conta |
|---|---|
| `actual_paid` | só pagamentos comprovados (voucher); reserva confirmada com pagamento `unknown` deixa a visão incompleta e **sem acerto** |
| `confirmed_commitments` | reservas confirmadas, pagas ou não (compromisso, não desembolso) |
| `projected_shared_costs` | confirmadas + `planned` + pré-selecionados **com preço** de referência (Fenghuang, Guangzhou) = projeção parcial do snapshot |
| `ownership_target` | divisão-alvo (Helen: Anjia, Shiguang, Fenghuang, Shenzhen; Dmitriy: Bolanting, Shile, Yangshuo, Guangzhou) + `target_share` 50/50 — **meta, não dívida** |

Desde o kit de 2026-12-07 nenhuma visão é dívida (`is_debt` só em `actual_paid` completo e verificado); a equalização é
`illustrative_not_debt`. Só custos compartilhados entram; custos solo (Budapeste, hospedagem em Moscou) e presentes
(`exclude_from_equalization`, Hotel National) ficam fora. Câmbio do ledger: `financial_ledger.snapshot.fx` com pivô BRL (EUR/BRL 6,1604
de 04/12; RUB/BRL 0,0683363 de 07/12; `costs.planning_fx`), datas mistas, só planejamento; a moeda original é a que vale; arredondamento
só na exibição. Equalização = (H − D) / 2. `costs.accommodation_ledger()` entrega em BRL/EUR/RUB: total comprometido, contribuição de
cada um, parte igual, média por noite de quarto e por pessoa-noite (noites × hóspedes), percentuais, equalização ilustrativa, pago
verificado (pessoa sem nada verificado = `null`, nunca 0) e as quatro visões; `costs.check_snapshot()` confere com o snapshot do
manifesto (`validate` → erro `LEDGER_SNAPSHOT_MISMATCH`).
Hotel sem preço ou sem pagador marca a visão como incompleta (`unknown_amount`, `unassigned_payer`).

## Imagens
Registro determinístico: `frontend/public/images/orbix/assets.json` (kit `ORBIX_image_kit_2027`). `scenic/` = ilustrações geradas
(capítulos), `hotels/` = fotos de anúncio (cards), `derived/` = recortes de capturas de anúncio para esconder preço antigo.
Variantes `.720.webp` alimentam `srcset`. O overlay mapeia hotel → imagem e guarda o texto alternativo em pt-BR/ru-RU/en.
A interface marca a origem de cada imagem (ilustração / foto de anúncio / conceito). Sem imagem verificada = placeholder (hoje: Madri).

## Telas
`/` Home (mapa-múndi gerado do manifesto: S01–S12, âncoras, waypoints; linha do tempo; próximas aquisições; resumo financeiro),
`/itinerary` (completa: preços, decisões, validação), `/itinerary/share` (apresentação para o Dmitriy: sem códigos de reserva,
pagamentos, preços, finanças ou rastreamento), `/acquisitions` (voos/trens/hotéis/experiências por ID) e `/finances`. PT/RU/EN
(preferência única `orbix.lang`). Geometria do mapa: `frontend/src/features/home/routeGeometry.ts` (pura, testada).

## Finanças (Travel Cost Intelligence, `itinerary/costs.py`)
Motor único em Decimal sobre o payload do manifesto: uma linha de despesa por obrigação (`tier` confirmed/projected/unknown,
alocação por beneficiário). Ida e volta comprada = uma linha (`finance.evidence` no overlay liga F01+F08 e F02 ao `fixed` do
trip.json, sem copiar localizador, bilhete ou cartão). Alternativas (`alternative_group`) são exclusivas; presente e premissas
pessoais são opcionais e ficam fora da base. Câmbio: snapshot por USD (`reference_fx.json` + `fx.json`, `as_of`, `stale` > 14 dias);
sem taxa = `null`. Acerto entre os dois: só hotéis (regra `(H−D)/2` de ledger.py). API: `GET /api/intel/itinerary/finance`,
`POST …/finance/scenario` (what-if, não grava, não altera confirmados), `GET/PUT …/finance/assumptions` (premissas por usuário no
servidor; cada um grava só as suas). Testes: `tests/test_finance.py`, `tests/test_finance_routes.py`.

## Comandos
```
python trip.py itinerary validate     # erros = exit 1
python trip.py itinerary audit        # destino excluído em qualquer busca ativa = exit 1
python trip.py itinerary summary      # inclui as quatro visões do ledger
python trip.py itinerary assets       # caminhos de imagem quebrados = exit 1
python trip.py itinerary rail [arq]   # agenda de trens; com arquivo, grava amostras de referência
python trip.py itinerary migrate [--apply]
```

## Estratégia de migração
1. **Dry run** (`itinerary migrate`): lista as mudanças; nada é gravado.
2. **Apply** (`--apply`): grava `tracking_source`; remove códigos excluídos dos `stages[]` antigos guardando-os em `excluded_removed`;
   desativa (não apaga) estágios vazios; marca `master_plan.superseded_by`.
3. **Proteção do histórico**: SHA-256 dos logs/bases antes e depois; se mudar, a migração aborta.
4. **Idempotência**: rodar de novo não muda nada.
5. **Rollback**: `git checkout -- config/trip.json config/airports.json config/cities.json`.
6. **CI**: `daily.yml` roda `itinerary validate` e `itinerary audit` antes de coletar.

## Fora do escopo do manifesto (por decisão)
`discovery.py`, `explore.py`, `itineraries.py`, `procurement.json`, Concierge e Pulse continuam lendo o plano anterior / `stages[]`
(sem excluídos). Catálogos editoriais mantêm Hong Kong/Chengdu como **histórico**; nenhum deles agenda buscas.
