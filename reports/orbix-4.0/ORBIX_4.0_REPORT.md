# ORBIX 4.0: Journey Execution Studio (relatório, 2026-12-10)

- **Branch:** `feature/orbix-4.0-execution-studio`, criada de `feature/orbix-itinerary-first-cleanup` @ d00e811.
- **Estado:** nada commitado, nada publicado, nenhum agendador reativado.
- **Remoções:** os dois mapas removidos (`WorldRouteMap.tsx` e `RouteMap.tsx`) estão marcados no índice do git (`git rm`). O resto ainda não está no índice.

## 1. Resultados reais dos testes

| Etapa | Resultado | Arquivo |
|---|---|---|
| Backend `python -m unittest discover -s tests` | **344 testes, OK** (eram 317 na linha de base) | `gate_python.txt` |
| `trip.py itinerary validate` | **OK**: 0 erros, 7 avisos, 15 não verificados | `gate_itinerary.txt` |
| `trip.py itinerary audit` (rota ativa) | **ok: true**, 0 violações | `gate_itinerary.txt` |
| `trip.py itinerary assets` | **assets OK** | `gate_itinerary.txt` |
| Frontend `npm run typecheck` | **OK** | `gate_frontend.txt` |
| Vitest | **47 testes, 8 arquivos, OK** | `gate_frontend.txt` |
| `npm run build` | **OK** (o chunk do MapLibre, de cerca de 800 kB, saiu do bundle) | `gate_frontend.txt` |
| Playwright (iPhone 14 Pro Max e desktop 1440) | **58 passaram, 4 pulados** | `gate_e2e.txt` |
| Playwright de autenticação (`run-auth.sh`) | **4 passaram** | `gate_e2e_auth.txt` |

Sobre os testes de ponta a ponta (Playwright):
- Os 4 pulados da suíte principal são os de autenticação. Eles não rodam sem `E2E_PASS` e foram cobertos pela suíte própria (`run-auth.sh`).
- A suíte de autenticação usa contas descartáveis com senha aleatória e uma API na porta 8767. A senha real nunca foi digitada.
- Achado: o `auth.spec.ts` esperava a tela antiga do Journey ("Across continents."), que saiu do app na versão 3.1. O teste estava quebrado antes desta branch. Atualizei o spec para a Home atual; o login, a recusa de senha errada e o modo "só leitura" continuam verificados.

### Regressões pedidas, com o teste que prova cada uma

| Garantia | Prova |
|---|---|
| A CA720 não é mais aquisição ativa | `test_orbix4.CA720Superseded`; E2E `acquisitions` (não está na fila; aparece no histórico) |
| Autorização no cartão não é emissão do bilhete | `TurkishIsNotTicketed` (`TICKETED_WITHOUT_NUMBER`); E2E: o F03 fica com estado `payment_approved_ticketing_pending` e linha `authorized` |
| Istambul aparece no mapa (conexão, não estadia) | `routeGeometry.test`, `flatAtlas.test`; E2E na Home e no share |
| A noite extra em Pequim continua em aberto | `AcquisitionPriority` (H_BEIJING_02 em P0, cadeia F03 → H_BEIJING_01) |
| NKG–DYG recebe P0 | `AcquisitionPriority`; E2E: a fila começa por F03, F04, H_BEIJING_02 |
| Janelas de venda de trem corretas | `RailSalesCalendar`; prioridade por janela em 2027-02-01 e 2027-02-06 |
| Hotel confirmado não é sobrescrito por observação | `AcquisitionPriority` (via `apply_offer`, `repriced: false`) |
| Desconhecido nunca vira zero | `UnknownNeverZero`; finanças: liquidação `null`, preço dos segmentos `null` |
| O share não leva dados financeiros nem de bilhete | `ShareSanitized` (chaves recursivas); E2E do share (sem 2768.63, 2675, IOF, `ticket_number` nem `issue_deadline`) |
| A base do mapa renderiza no celular e no desktop | `flatAtlas.test` (viewBox nas duas proporções); E2E nos dois projetos, incluindo o modo escuro |
| Nenhum destino excluído entra na fila ativa | `ActiveQueue` e `itinerary audit` |

## 2. Capturas de tela (`reports/orbix-4.0/shots/`)

As imagens foram geradas pelos E2E nos projetos iPhone 14 Pro Max e desktop 1440 px:

| O que mostra | Arquivos |
|---|---|
| Home | `home-desktop`, `home-iphone-pro-max` |
| Corredor das montanhas (base 50m) | `home-mountains-*` |
| Modo escuro | `home-dark-desktop` |
| Fila de prioridade | `acquisitions-queue-*` |
| Aba Voos | `acquisitions-*` |
| Itinerário | `itinerary-desktop`, `itinerary-iphone-pro-max` |
| Itinerário em russo | `itinerary-ru-desktop` |
| Share | `itinerary-share-*` |

Achado na revisão visual: o viewBox do SVG estava sendo escrito como x1/y1 em vez de largura/altura. Por isso o mapa aparecia deslocado e o foco nas montanhas ficava vazio. Corrigi e adicionei um teste para isso. As capturas acima já são da versão corrigida.

## 3. Arquivos alterados

### Dados e configuração
| Arquivo | O que mudou |
|---|---|
| `config/itinerary/china_russia_2027.json` | Manifesto 2026-12-10 (pedido Turkish, H_BEIJING_02, CA720 substituída, snapshot financeiro) |
| `config/itinerary/archive/china_russia_2027.v3-2026-12-07.json` | Novo: cópia byte a byte do anterior |
| `config/itinerary/china_russia_2027.repo.json` | Overlay: F03 via IST, waypoint de Istambul, `superseded.CA720`, 7 capítulos, `acquisition_policy`, `rail_stations`, evidência financeira |
| `config/itinerary/financial_snapshot.json` | Espelho do snapshot |
| `config/itinerary/journey_daily.pt_ru.json` | Guia editorial de 42 dias |
| `config/pulse.json` | BUD-PEK marcado como `historical_superseded` |
| `.github/workflows/ca720.yml` | Job com `if: false`; o `schedule` continua comentado |
| `scripts/manifest_v2026_12_10.py` | Novo: migração idempotente |

### Backend
| Arquivo | O que mudou |
|---|---|
| `src/flightintel/itinerary/acquisitions.py` | Novo: motor de prioridade e calendário de venda de trens |
| `manifest.py`, `validate.py`, `costs.py`, `view.py`, `tracking.py` | Atualizados para o pedido Turkish, a fila única e os estados de pagamento |
| `intel/ca720_watch.py`, `intel/pulse.py`, `cli.py` | Aposentadoria da CA720 |

### Frontend
| Arquivo | O que mudou |
|---|---|
| `features/atlas/projection.ts`, `FlatAtlas.tsx`, `RouteAtlas.tsx` | Novos: o Flat Atlas |
| `public/geo/countries-50m.json` | Novo: Natural Earth 4.1 via world-atlas 2.0.2, licença ISC |
| `features/home/routeGeometry.ts` | Passa a tratar conexão (`via`) e o estado `authorized` |
| `HomePage.tsx`, `ItineraryPage.tsx` | Usam o Flat Atlas |
| `AcquisitionsPage.tsx`, `model.ts` | Fila, calendário e histórico |
| `Chapters.tsx`, `Journey.tsx`, `i18n.ts` (home e itinerary) | Capítulos do overlay e dia em manhã/tarde/noite |
| `PulsePage.tsx` | CA720 recolhida como histórico |
| `services/api/itinerary.ts` | Tipos novos |
| `styles/index.css`, `vite.config.ts`, `package.json`, `package-lock.json` | MapLibre removido |
| `features/home/WorldRouteMap.tsx`, `features/itinerary/RouteMap.tsx` | **Removidos** depois de confirmar que não tinham outros consumidores |

### Testes
- `tests/test_orbix4.py` (novo) e `tests/test_itinerary_manifest.py`.
- `frontend/tests/flatAtlas.test.tsx` (novo), `routeGeometry.test.ts` e a fixture regenerada da API.
- Os quatro specs E2E.

### Documentação
- `README.md`, `docs/ITINERARY_MANIFEST.md` e `docs/HANDOFF.md` reescritos.
- Este relatório e os arquivos `gate_*.txt`.

### Não toquei
- `research/budapest_beijing/`
- `artifacts/`
- `config/finance_profile.json`
- `data/observations/price_observations.jsonl`: as 64 linhas a mais no diff vieram do processo externo que alimenta o log.

## 4. Segurança
- Varri o diff e os arquivos novos atrás de cartão (16 dígitos), CVV, passaporte, chave de API, token de bot, e-mail e número de bilhete. **Nada encontrado.** "Passaporte" aparece só como orientação genérica no guia (por exemplo, "levar o passaporte").
- O pedido Turkish guarda valores, mas não guarda número do cartão, número do pedido, localizador, bilhete nem assento (todos `null`).
- O share passa por lista branca e o status do bilhete vira "pending". Isso está verificado no payload e na página.
- O mapa não depende de terceiros: as fronteiras vêm do mesmo domínio (`/geo/*.json`). Não há tiles, CDN nem WebGL.
- Os testes de autenticação usam contas descartáveis com hash PBKDF2 criado só para a execução. O cookie é HttpOnly e a senha não fica no `localStorage`.
- Nenhum agendador, cron ou workflow foi reativado. A CA720 aborta no CLI (`ensure_active`).
- **Bloqueios do classificador de permissões:**
  - Editar `CLAUDE.md` foi bloqueado. Abaixo está o texto proposto para a Helen aplicar, se quiser.
  - Criar `.claude/launch.json` também foi bloqueado. Os servidores de teste rodaram pelo fluxo documentado em `docs/MIGRATION_REACT.md`.

Texto proposto para o `CLAUDE.md`, a ser acrescentado depois da linha da CA720:

> ORBIX 4.0 (2026-12-10, branch feature/orbix-4.0-execution-studio; ver docs/HANDOFF.md): F03 = Turkish via Trip.com BUD→IST→PEK 14/fev 09:10 → 15/fev 05:10, **pagamento aprovado, bilhete NÃO emitido** (bilhete/localizador/assento = null até verificar). CA720 = histórico (sem coleta/alerta). Pequim 15–19/fev; H_BEIJING_02 (15–16) é obrigação aberta. Fila única de compras: `itinerary/acquisitions.py` (P0–P3). Mapa: Flat Atlas SVG (`frontend/src/features/atlas/`), sem MapLibre.

## 5. Migração

1. **Arquivamento.** O manifesto 2026-12-07 foi copiado byte a byte para `archive/…v3-2026-12-07.json`. O sha256 começa com `cad2e2e2e0ad3f1c` e é igual ao do `HEAD`. O manifesto novo começa com `b72b87a0f6020189`.
2. **Script.** `scripts/manifest_v2026_12_10.py` é idempotente: rodar de novo não muda nada. Ele deixa uma revisão (`revision`) registrando que a mudança foi autorizada pela Helen.
3. **F03.** Saiu de `flight_tracking` e entrou em `booked_flights`:
   - dois segmentos, cada um com o seu fuso;
   - conexão de 110 min em IST e 780 min no total, conferidos pelo `validate` em UTC;
   - bagagem de 20/8/4 kg;
   - checkout de BRL 2.675,00 e autorização de BRL 2.768,63, com diferença de BRL 93,63 compatível com IOF de 3,5% (inferido);
   - liquidação `null`;
   - emissão pendente, com prazo em 2026-12-11T17:14+01:00.
4. **CA720.** Foi para `superseded_acquisitions` (sem coleta e sem alerta). O histórico de preços continua ligado como `F03~CA720`. CA898 e CA897 seguem intactas.
5. **Pequim.** Chegada em 15/fev, 4 noites. A reserva Anjia de 16–19/fev não foi alterada. Entrou H_BEIJING_02 (15–16/fev) como obrigação não reservada: BRL 219 é oferta observada, não reserva. A contingência C01 passa a `triggered` e a C02 a `not_triggered`.
6. **Finanças.** O F03 é uma obrigação solo da Helen, com IOF contado uma vez só. Ela tem BRL 2.768,63 autorizados e não liquidados. O snapshot é conferido pelo `validate` (`LEDGER_SNAPSHOT_MISMATCH`).
7. **Legado.** `master_plan`, `procurement.json`, `discovery`, `explore`, `itineraries`, `pulse.json` e os insights pré-calculados ainda têm consumidores ativos: webapp, CLI, `api/index.py`, `scripts/build_data.py` e testes. Por isso **não foram removidos**; estão documentados como fora do escopo do manifesto. Saíram só o que não tinha mais consumidor: os dois mapas antigos, o MapLibre e a função `upcoming` (fila ordenada por data).
8. **Rollback.** `git checkout -- config/itinerary/` restaura os arquivos versionados. Depois, apagar o arquivo novo `archive/…v3-2026-12-07.json`, que não está versionado.

## 6. Pendências e limites honestos
- **Ação da Helen até 11/12/2026 17:14 CET:** conferir a emissão do bilhete Turkish no pedido da Trip.com.
- O horário de abertura de venda nas estações (12306) não foi verificado: aparece como "não verificado".
- As regras de reserva das atrações (campo `rule` no guia) estão em inglês e aparecem marcadas como "regra a verificar".
- O EN do guia é parcial e está sinalizado: onde não há texto em inglês, aparece o PT com o selo "· PT".
- O manifesto tem H_BEIJING_02 com 1 hóspede, mas a estadia lista dois viajantes. O `validate` acusa `GUESTS_MISMATCH`. É uma proposta (`guests_basis`) que precisa de decisão.
