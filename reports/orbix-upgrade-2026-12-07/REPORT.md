# ORBIX — integração do kit `ORBIX_upgrade_20261207.zip` (2026-12-07)

Branch `feature/orbix-itinerary-first-cleanup`. **Nada foi commitado nem mergeado.** Kit extraído numa pasta temporária vazia
(fora do repo); os 32 arquivos foram lidos antes do uso (README, IMPLEMENTATION, validador, manifesto, ledger, agenda, registro,
preview e as 24 imagens + `shile.webp` conferidas por tipo/dimensão).

## O que mudou
| Área | Mudança |
|---|---|
| Manifesto | `config/itinerary/china_russia_2027.json` substituído **byte a byte** pelo do kit (o kit é a nova revisão gerada pela Helen; comparação por ID estável: nenhum ID criado/removido/renomeado). Anterior em `archive/china_russia_2027.v2-2026-12-06.json`. Diferenças: Bolanting confirmado/pago (RUB 6.960,69), Shile confirmado (RUB 3.762,33, pagamento desconhecido), detalhes de Anjia/Shiguang, F03 `latest_evidence` (HUF 162.000 classe T rejeitado, `ticketed: false`), `expected_sale_date` T01–T07, D3967 como alternativa não verificada de T04, `financial_ledger.snapshot` no lugar de `current_projection_eur`. |
| Overlay | `china_russia_2027.repo.json`: `for_manifest.version` 2026-12-07; `H_ZHANGJIAJIE_01 → hotels/shile.webp` + alt PT/RU/EN; destino do X04 = Shile (Yongding), não Wulingyuan. |
| Dados novos | `journey_daily.pt_ru.json` (42 dias PT/RU) e `financial_snapshot.json` (idêntico ao snapshot do manifesto, conferido). |
| Finanças (`costs.py`, motor único) | `planning_fx`/`to_planning` (câmbio do snapshot, pivô BRL), `accommodation_ledger` (BRL/EUR/RUB: total, contribuições, parte igual, média por noite de quarto e por pessoa-noite, %, equalização ilustrativa, pago verificado, quatro visões), `check_snapshot`. `ledger.py` passa a converter pelo mesmo câmbio; projeção inclui referências com preço; `target_share`; nenhuma visão é dívida; visão "pago" sem acerto enquanto houver pagamento desconhecido. |
| Validação | `LEDGER_SNAPSHOT_MISMATCH` (motor × snapshot, tolerância 0,02). `load_journey` rejeita estadia desconhecida, data duplicada/lacuna, status inválido, tradução faltando. |
| View/API | `/api/intel/itinerary`: `journey`, `accommodation_ledger`, `latest_evidence`/`expected_sale_date` nos trechos, decisão P0 explícita "HUF 162000 classe T … rejeitado, não é tarifa executável". `/share`: sem `ledger`, pagador, preços, pagamento, cancelamento, avaliação, nota de privacidade com "voucher"; editorial reduzido a título/capítulos/nota do National. |
| Imagens | `assets.json` do kit adotado (24 itens) + `width/height` do `shile.webp` (304×144, lidos do arquivo) e "Zhangjiajie hotel" fora de `missing`. Nenhuma imagem gerada. |
| Frontend | Home: rota cronológica (15 trechos GRU→MAD … MAD→GRU), foco Viagem inteira / China / **Corredor das montanhas**, nota "também o início da viagem" em Madri. `/itinerary`: agenda dia a dia em cada capítulo (PT/RU; EN mostra o PT com aviso "English fallback"), cards de hotel (categoria, datas, noites, hóspedes, original + BRL/EUR/RUB, pessoa-noite, pagador, estado do pagamento, arredores, cancelamento, nota Tianmen ≠ Wulingyuan), ledger em três moedas, National como presente. `/itinerary/share`: sem seção de dinheiro nem chips de pagador/pagamento. |
| Testes | Python: ledger/snapshot, desconhecido ≠ zero, confirmado ≠ pago, presente fora, agenda, CA720, trem T−14, share. Vitest: cronologia e foco. Playwright: agenda PT/RU/EN, ledger × API, share sem dados privados, mapa cronológico/foco. |
| Docs | `docs/ITINERARY_MANIFEST.md`. (`CLAUDE.md` **não** foi alterado: a edição foi bloqueada pela política de permissões; ver pendências.) |

## Resultados
| Comando | Resultado |
|---|---|
| `python -X utf8 -I validate_kit.py` (no kit extraído) | `OK: 42 days, 24 assets, 4 confirmed hotels, 9 nights, financial and rail checks` (sem `-X utf8` o script do kit falha no Windows por ler em cp1252) |
| mesmas checagens contra o repo (registro em `frontend/`) | `OK (repo): 42 days, 24 assets, …` + snapshot do arquivo = snapshot do manifesto |
| `python -m unittest discover -s tests` | 317 testes, OK |
| `python trip.py itinerary validate` | OK (0 erros; 7 warnings e 13 unverified já conhecidos: horários, Pequim/Budapeste conforme F03) |
| `python trip.py itinerary audit` | `ok: true`, 0 violações (nenhum destino excluído em busca ativa) |
| `python trip.py itinerary assets` | `assets OK` |
| `python trip.py itinerary migrate` | dry-run, `changes: []` (idempotente) |
| `npx tsc -b --noEmit` | OK |
| `npx vitest run` | 7 arquivos, 38 testes, OK |
| `npx playwright test` (desktop + iPhone 14 Pro Max) | 58 passaram, 4 pulados (login: exigem `E2E_PASS`) |

Ledger reproduzido pelo motor (Decimal, arredondado só na saída): total BRL 1.400,28 · EUR 227,30 · RUB 20.490,97; Helen BRL 667,51,
Dmitriy BRL 732,77 (47,67% / 52,33%); parte igual BRL 700,14; BRL 155,59 por noite de quarto (9 noites); BRL 77,79 por pessoa-noite
(18 pernoites); equalização ilustrativa Helen → Dmitriy BRL 32,63 · EUR 5,30 · RUB 477,53; pago verificado só Bolanting
(Dmitriy RUB 6.960,69); Helen `null` (nada verificado); projeção parcial EUR 391,30 (não é o total da viagem).

Isolamento do agendador: a agenda diária só é lida por `manifest.load_journey` → `view.py`; nenhum job, workflow, tool ou script a lê
(grep), e o teste `DailyJourney` confere que nenhum texto vira busca. Histórico de preços: o log `price_observations.jsonl` não foi
editado por esta integração (0 linhas removidas/alteradas no diff); durante a sessão outro processo **acrescentou** 2 linhas
(agora 52 linhas novas não commitadas, antes 50). `research/budapest_beijing/` intocado.

Screenshots: `screenshots/` (home, foco montanhas, itinerary PT, RU, ledger e share; desktop e mobile).
