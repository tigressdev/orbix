# ORBIX 4.0 — Journey Execution Studio (passagem de bastão, 2026-12-10)

Branch `feature/orbix-4.0-execution-studio`, criada de `feature/orbix-itinerary-first-cleanup` (d00e811). **Nada commitado, nada publicado.**
O handoff anterior (ORBIX 2.1) está no histórico do git. Relatório completo: `reports/orbix-4.0/ORBIX_4.0_REPORT.md`.

## Arquitetura (o que manda em quê)
```
config/itinerary/china_russia_2027.json        manifesto 2026-12-10 (anterior byte a byte em archive/…v3-2026-12-07.json)
config/itinerary/china_russia_2027.repo.json   overlay: horários/conexões das âncoras, waypoints (IST), capítulos editoriais,
                                               política de aquisição, estações de trem, CA720 substituído
config/itinerary/journey_daily.pt_ru.json      guia de 42 dias (recomendação, nunca reserva)
src/flightintel/itinerary/
  manifest.py      carga manifesto + overlay → modelo interno; valida o guia
  validate.py      consistência (segmentos com fuso, conexão, autorização × checkout, bilhete sem número, substituído ativo, ledger)
  acquisitions.py  motor de prioridade P0–P3 + estados + calendário de venda de trens (fila única)
  costs.py         motor financeiro único (observado · meta · compromisso · autorizado · liquidado)
  view.py          payload /api/intel/itinerary e /share (lista branca; status do bilhete vira "pending" no share)
frontend/src/features/atlas/   Flat Atlas (projection.ts, FlatAtlas.tsx, RouteAtlas.tsx) — Home, Itinerary e share
frontend/src/features/home/routeGeometry.ts   geometria pura (via/IST, estado authorized), testada
```

## Regras que o código impõe
- Pagamento aprovado ≠ bilhete emitido. F03 fica `payment_approved_ticketing_pending` até alguém gravar o número do bilhete;
  marcar `ticketed` sem número = erro `TICKETED_WITHOUT_NUMBER`.
- Desconhecido é `null`, nunca zero (bilhete, localizador, assento, voo do 1º segmento, liquidação do cartão).
- Reserva confirmada nunca é sobrescrita por oferta (`pricing.apply_offer`; o motor marca `evidence.repriced: false`).
- Amostra de trem de referência nunca representa a data-alvo (`samples_represent_target_date: false`).
- CA720: histórico. `trip.py ca720` aborta (`ensure_active`), workflow com `if: false` e sem `schedule:`.
- Share: sem preço, pagamento, pagador, bilhete, localizador ou prazo de emissão (teste recursivo de chaves + E2E).

## Próximos passos (para a Helen)
1. **Até 11/12/2026 17:14 CET**: conferir no pedido Trip.com se o bilhete Turkish foi emitido; gravar o número no manifesto
   (`ticketing.ticket_number`) e mudar o status para `ticketed`; conferir a fatura do cartão (`settlement`).
2. Comprar NKG→DYG 22/fev (P0) e a noite extra em Pequim 15–16/fev (P0).
3. Horário de abertura de venda das estações (12306) continua não verificado: preencher `rail_stations.*.sale_time_local` ao ler.
4. Revisar `CLAUDE.md` (a sessão não conseguiu editá-lo; ver relatório).

## Como validar
```
python -m unittest discover -s tests
python trip.py itinerary validate && python trip.py itinerary audit && python trip.py itinerary assets
cd frontend && npm run typecheck && npm test && npm run build
FI_USERS='{}' python trip.py serve --port 8766   +   API_URL=http://localhost:8766 npx vite preview   →   npx playwright test
bash frontend/e2e/run-auth.sh                     # contas descartáveis, senha aleatória
```
