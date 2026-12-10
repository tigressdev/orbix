# China 2027 — otimizador de rotas e tarifas

## ORBIX 4.0 — Journey Execution Studio (branch `feature/orbix-4.0-execution-studio`, não publicada)

Fonte de verdade: `config/itinerary/china_russia_2027.json` (manifesto 2026-12-10) + overlay `china_russia_2027.repo.json`;
motor em `src/flightintel/itinerary/`. Detalhes: [docs/ITINERARY_MANIFEST.md](docs/ITINERARY_MANIFEST.md); passagem de bastão: [docs/HANDOFF.md](docs/HANDOFF.md).

- **Home `/`**: Flat Atlas (mapa plano SVG, Natural Earth empacotado, sem tiles nem WebGL), rota cronológica, fila de prioridade, finanças.
- **Itinerary `/itinerary`** e **share `/itinerary/share`**: mesmo mapa; guia editorial de 42 dias em 7 capítulos (PT/RU, EN parcial);
  o share não leva preço, pagamento, bilhete nem reserva.
- **Acquisitions `/acquisitions`**: uma fila só (P0–P3) calculada no servidor (`itinerary/acquisitions.py`), calendário de venda de trens
  (T−14, fuso local), histórico do que foi substituído (CA720).
- **Finances `/finances`**: motor único `itinerary/costs.py`; observado ≠ meta ≠ compromisso ≠ autorizado ≠ liquidado; desconhecido = `null`.

Frontend React/Vite em `frontend/`: `npm run dev`, `npm run typecheck`, `npm test`, `npm run build`, `npm run e2e`
(precisa da API de testes: `FI_USERS='{}' python trip.py serve --port 8766` e `API_URL=http://localhost:8766 npx vite preview`;
autenticação: `bash frontend/e2e/run-auth.sh`, contas descartáveis com senha aleatória).

## Fatos confirmados
- GRU → MAD: CA898, 11/fev/2027, chega em Madri **22:35**. MAD → GRU: CA897, **25/mar/2027 22:30** (não endossável).
- MAD → BUD: FR6713, 12/fev 06:00 (comprado em 02/12/2026).
- BUD → IST → PEK: Turkish Airlines via Trip.com (F03), 14/fev 09:10 → 15/fev 05:10. **Pagamento aprovado, emissão do bilhete pendente**
  (prazo 11/12/2026 17:14 CET). Número do bilhete, localizador e assento ainda desconhecidos.
- Hotéis confirmados e o que falta comprar: `trip.py itinerary summary` ou `/acquisitions`. Contexto: `docs/CONTEXT.md`.

## Uso
Python 3.11+, sem pacotes.

```bash
python trip.py demo                         # dados SINTÉTICOS: testa tudo offline (grava data/demo.sqlite e site/index.html)
python -m unittest discover -s tests        # regras de itinerário
python trip.py plan                         # tamanho do grid e conta de cota
export SERPAPI_KEY='...'                    # PowerShell: $env:SERPAPI_KEY='...'
python trip.py run                          # coleta até max_searches_per_run buscas (mais antigas primeiro)
python trip.py build --top 10               # melhores itinerários completos
python trip.py report                       # site/index.html
python trip.py alert --dry-run              # queda >= alert_drop_percent vs. menor valor já visto
```

## Servidor local
```bash
python trip.py serve          # http://localhost:8765  (somente 127.0.0.1), login obrigatório
python trip.py itinerary validate|audit|assets|summary|rail
```
O estudo de rotas anterior (Journey, árvore de decisão, Compare, Insights, mapa MapLibre) saiu do app; o motor de descoberta e os
endpoints antigos continuam no backend para a coleta histórica (ver `docs/ITINERARY_MANIFEST.md → Fora do escopo`).

Cotações lidas à mão do Google Flights entram com `python trip.py import data/quotes/browser_quotes_YYYY-MM-DD_*.txt` (provider `browser`, vencem em 7 dias).
`python trip.py outbound` imprime o comparativo Madri→Pequim no terminal.

## Estrutura
```text
config/trip.json       regras, estágios de busca, custos estimados  ← o que você edita
config/airports.json   cidade e fuso de cada aeroporto
src/flightintel/       itinerary/ (manifest, validate, acquisitions, costs, view…) · intel/ · core · planner · providers/ · webapp · cli
frontend/              React + Vite + TypeScript (features/atlas = Flat Atlas; home, itinerary, acquisitions, finance, price-pulse)
api/index.py           entrada da função Python do Vercel (WSGI)
scripts/               build_data.py (gera banco e análise do deploy) · make_user.py (usuários)
tools/                 gflights_extract.js (extrator da rotina diária)
tests/                 regras de itinerário (buffer, prazo, cidade obrigatória, self-transfer)
docs/                  ARCHITECTURE · PROVIDERS (APIs) · RISKS (Rússia, visto, bilhetes separados)
.github/workflows/     coleta diária; histórico na branch `data`
```

## Limitações
- Hoje só há 1 provider real (SerpApi). O grid (348 buscas) não cabe num plano pequeno — ver `docs/PROVIDERS.md`.
- Ranking é por custo; não valoriza dias de viagem. Hotéis/bagagem são estimativas editáveis (`costs_brl`).
- Não verifica visto/entrada, bagagem real nem disponibilidade no checkout. Veja `docs/RISKS.md`.
- Não compra nada. A reserva é manual no site da companhia.

Ver `CLAUDE.md` para continuar o projeto no Claude Code/CoWork.
