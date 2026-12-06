# ORBIX 3.1: roteiro em primeiro lugar, limpeza e Travel Cost Intelligence

Branch `feature/orbix-itinerary-first-cleanup`, a partir de `main` @ `1a82e68` (depois dos PRs #8 e #9). Data: 2026-12-06.
Nada foi mergeado nem publicado. Não houve compra, reserva ou pagamento, nem chamada a API paga.

## 1. O que mudou

| Área | Antes | Depois |
|---|---|---|
| Home `/` | JourneyPage: workspace de exploração, "plano anterior", chamadas a `/api/intel/plan` e `/api/discover` | Mapa-múndi gerado do manifesto (S01–S12 em ordem, âncoras, waypoint de Guilin), linha do tempo, próximas aquisições, decisões P0/P1 e resumo financeiro. Sem chamadas de descoberta |
| Navegação | Home, Itinerary, Explore, Pulse, More | Home, Itinerary, Acquisitions, Pulse, Finances. More fica no rodapé da barra lateral (desktop) e no ícone do cabeçalho (celular) |
| Orçamento | BudgetBar do cenário livre (USD) | LedgerBar: saldo de reservas confirmadas do razão canônico, com as quatro visões |
| Finanças | — | `/finances`: motor único em Decimal, cartões de Helen (BRL) e Dmitriy (RUB) em 4 moedas, 5 abas, filtros, calculadora de cenários, premissas salvas no servidor, exportação CSV/JSON |
| Aquisições | — | `/acquisitions`: voos, trens, hotéis e experiências pelos IDs do manifesto, com status, evidência, alvo e próxima ação |
| Pulse | Todas as rotas coletadas misturadas | Mostra por padrão só as rotas de trechos em aberto (F03, F05, F06, F07), com etiqueta do ID. O histórico fica num botão explícito. Gateways e busca livre de datas ficam num bloco recolhido "Pesquisa e contingência" |
| More | Atlas, Concierge, Oportunidades | Explore (pesquisa), Concierge (pesquisa), Oportunidades (histórico), Preferências. `/atlas` e `/journey` redirecionam para `/` |
| Vercel | includeFiles sem câmbio, observações e gateways | Pacote simulado igual ao repositório em todas as rotas usadas |

Desenho dos dados: o mapa, a Home, Aquisições e a LedgerBar usam a mesma consulta (`GET /api/intel/itinerary`).
Finanças usa `GET /api/intel/itinerary/finance`. Nenhum total é somado no navegador.

## 2. Resultados de teste (rodados nesta branch)

| Suíte | Antes (`1a82e68`) | Depois (`HEAD`) |
|---|---|---|
| Python `unittest discover` | 283 OK | **311 OK** (+21 `test_finance`, +7 `test_finance_routes`) |
| `trip.py itinerary validate/audit/assets/rail/migrate` | exit 0 ×5 | exit 0 ×5 |
| `tsc -b --noEmit` | OK | OK |
| Vitest | 33 OK | **36 OK** (+11 `routeGeometry`; −8 de `baggage`/`candidate`, que cobriam módulos removidos) |
| `vite build` | OK | OK |
| Playwright (iPhone 14 Pro Max + desktop) | 36 ok, 4 skip, **4 falhas** (moscow, Russia-first: antigas) | **50 ok, 4 skip, 0 falhas** |

Os 4 pulados são os testes de login (`auth.spec.ts`): precisam do servidor com usuários e já eram pulados antes.
Saídas completas: `baseline_tests.txt`, `baseline_e2e.txt` e `bundle_after.txt`.

## 3. Hashes protegidos (`protected_hashes_before.txt` → `protected_hashes_after.txt`)

- Iguais byte a byte:
  - manifesto canônico `china_russia_2027.json` (d3ef1f26…);
  - arquivo v1;
  - `data/deploy/quotes.sqlite`;
  - `reference_fx.json`;
  - as 31 cotações `browser_quotes_*.txt`.
- `china_russia_2027.repo.json` (overlay) mudou de propósito: +7 linhas, só o bloco `finance.evidence`.
- `data/observations/price_observations.jsonl` mudou **só na cópia local**: 6 linhas acrescentadas hoje (06:01–07:05) pelas leituras agendadas do CA720, não por este trabalho.
  - O conteúdo commitado é idêntico ao da linha de base (`git diff 1a82e68..HEAD -- data/` vazio).
  - Essas linhas ficaram fora dos commits; cabe a você decidir se entram.

## 4. Travel Cost Intelligence

### Motor (`src/flightintel/itinerary/costs.py`)
- **Linhas de despesa:** uma por obrigação, com `tier` confirmed / projected / unknown e pesos de alocação por beneficiário.
- **Bilhete GRU–MAD–GRU:** fica numa linha só (`EXP_F01_F08_BUNDLE`, `segment_prices` nulo). Não é dividido por trecho, porque não há evidência para essa divisão.
- **Alternativas** (`G_SZ_SH`: F05 voo vs T07 trem): só a escolhida entra na base. A outra aparece como comparação.
- **Itens opcionais:**
  - O presente Hotel National e as premissas pessoais ficam fora da base.
  - Só entram num cenário, por inclusão explícita.
- **Câmbio:**
  - Snapshot por USD vindo de `reference_fx.json` + `fx.json`, com `as_of`.
  - `stale` quando tem mais de 14 dias.
  - Uma moeda sem taxa resulta em `null`, nunca em 0.
- **Acerto entre vocês:** só hotéis, com a regra existente `(H−D)/2` de `ledger.py`. As quatro visões do razão continuam intactas.

### Números de hoje (EUR, parte conhecida)

| | Helen | Dmitriy | Juntos |
|---|---|---|---|
| Custo projetado | 2 688,51 | 891,28 | 3 579,79 |
| Reservas confirmadas | 711,70 | 54,18 | 765,88 |
| Já pago | 657,52 | 0,00 | — |
| Confirmado, não pago | 108,35 | 0,00 | — |
| Ainda a comprar (estimado) | 75,00 | 1 339,97 | — |
| Itens sem preço | 18 | 17 | 18 linhas |

- Reconciliação contra as linhas de despesa: 0,00 (confirmado) e 0,00 (projetado). Nada ficou sem pessoa atribuída.
- Hospedagem: média ponderada de EUR 15,88 por pessoa e noite, sobre 11 noites. O quarto custa EUR 31,76 por noite. Só 11 das 33 noites têm preço.
- Acerto de hotéis:
  - confirmado: Dmitriy → Helen EUR 54,18;
  - projetado: Dmitriy → Helen EUR 15,68.
- Sem quem pague definido: F03, F04 e F07.
- Fora da base: Hotel National (opcional) e T07 (alternativa não escolhida).

### Persistência e privacidade das premissas
- **Onde ficam:** no servidor, por usuário (`finance-assumptions:{user}`), em SQLite local ou Upstash. Não ficam só no localStorage.
- **Quem pode mudar:** cada pessoa só grava as próprias premissas. O servidor ignora `?user=` e `body.user` no PUT; a outra pessoa só lê.
- **Validação no servidor:**
  - IDs no formato `ASM_*`;
  - categorias e bases de cálculo da lista fixa;
  - valor ≥ 0 ou nulo;
  - moeda conhecida;
  - viajantes existentes;
  - limite de 200 itens e 200 KB.
- **No Vercel sem Upstash:** o PUT responde 501 com mensagem clara, e a tela mostra o aviso "não pode ser salvo".
- **O que nunca aparece em Finanças, na exportação ou no share** (há teste para isso):
  - números de bilhete;
  - "Revolut";
  - assento;
  - passaporte.
- O share (`/itinerary/share`) não tem nenhum campo financeiro (testado na API e no navegador).

## 5. Inventário de remoção (com prova)

Prova: o grafo estático e dinâmico de imports a partir de `frontend/src/main.tsx` (`python reports/orbix-3.1/tools/graph.py frontend/src`).
Os 14 módulos abaixo formavam um conjunto fechado: cada um só era importado por outro do próprio conjunto. Depois da remoção, há 0 módulos inalcançáveis.

| Removido | Era importado só por |
|---|---|
| `features/journey/JourneyPage.tsx` | — (rota `/` antiga) |
| `features/journey/PlanTimeline.tsx` | JourneyPage |
| `features/atlas/AtlasPage.tsx` | — (rota `/atlas`, agora redireciona) |
| `features/atlas/AtlasMap.tsx` | AtlasPage, JourneyPage |
| `features/explore/ExplorePanel.tsx` | AtlasPage, JourneyPage |
| `features/explore/CandidateCard.tsx`, `FlightCard.tsx` | ExplorePanel |
| `components/shared/AirlineLogo.tsx` | FlightCard, JourneyPage |
| `features/budget/BudgetBar.tsx`, `BudgetSheet.tsx` | — / BudgetBar |
| `lib/lodging.ts` | JourneyPage |
| `lib/baggage.ts` | FlightCard |
| `services/api/discover.ts` | ExplorePanel, CandidateCard |
| `services/api/plan.ts` | PlanTimeline |
| `tests/baggage.test.ts`, `tests/candidate.test.tsx` | testavam só os módulos acima |
| `e2e/journeys.spec.ts`, `e2e/smoke.spec.ts` | Home e Atlas antigos (substituídos por `home`/`finance`/`acquisitions.spec.ts`) |

- **Mantidos de propósito:**
  - `features/atlas/geo.ts`, usado pelo novo mapa;
  - o store do studio e os cenários salvos;
  - `/explore`;
  - todo o backend: `discovery.py`, `scheduler.py` e as rotas `/api/discover`, `/api/evaluate`, `/api/options` e `/api/intel/plan`, ainda usados pela CLI, pelos testes e pelo app vanilla em `public/`.
- `frontend/tsconfig.tsbuildinfo` saiu do git e entrou no `.gitignore` (cada typecheck reescrevia o arquivo).
- A regra de bagagem de ≥20 kg continua no backend (`INSUFFICIENT_BAGGAGE` em gateways e Quali-T).

## 6. Compatibilidade de API e rotas

| Rota | Estado |
|---|---|
| `GET /api/intel/itinerary`, `/share` | Sem mudança de contrato. O payload ganhou `finance` normalizado do overlay só no manifesto interno, não na resposta |
| `GET /api/intel/itinerary/finance[?user=]` | **Nova** (login obrigatório; `?user=` só lê) |
| `POST /api/intel/itinerary/finance/scenario` | **Nova**. Não persiste nada. Recusa mudar linha confirmada (400) |
| `GET`/`PUT /api/intel/itinerary/finance/assumptions` | **Nova**. PUT grava só as premissas do próprio usuário; 501 sem armazenamento no servidor |
| `/api/discover`, `/api/evaluate`, `/api/options`, `/api/intel/plan` | Mantidas. O app React não chama mais nenhuma delas (testado na Home) |
| `/api/intel/ca720` | Sem o razão de câmbio privado (Vercel), responde 200 com custo de execução `null`. Antes: 500 |
| `/api/intel/payments` | Continua 500 no Vercel: depende de `config/finance_profile.json`, que é privado e está fora do git. O app não usa essa rota |
| `/api/intel/opportunities` | 501 no Vercel, como antes (precisa das cotações `.txt`) |
| Front `/`, `/finances`, `/acquisitions` | `/` mudou de conteúdo; as outras duas são novas |
| Front `/atlas`, `/journey`, `*` | Redirecionam para `/` |
| Front `/explore`, `/itinerary`, `/itinerary/share`, `/pulse`, `/more/*` | Mantidas |

## 7. Vercel e dados
- **Simulação do pacote** (`python reports/orbix-3.1/tools/vercel_sim.py . bundle|full`): arquivos rastreados ∩ `includeFiles` − `.vercelignore`, com as rotas chamadas em processo com `FI_HOSTED=1`. Antes da correção:
  - Finanças com câmbio todo `null`, portanto tudo "desconhecido";
  - histórico de preços do itinerário vazio;
  - `/api/intel/gateways` com 500.
- **Correção:** o `includeFiles` passou a incluir `data/fx.json`, `data/intel/**`, `data/observations/**`, `data/gateways/**`, `data/packages/**`, `data/benchmarks/**` e `data/rail/**`. Depois disso, o pacote (135 arquivos) responde igual ao repositório completo em todas as rotas usadas.
- **`.vercelignore`:** sem mudança. Já exclui `data/quotes`, os sqlite locais, `ticket/`, `extracted/`, PDFs e `tests`.
- **Workflows** (`daily.yml`, `ca720.yml`):
  - Continuam só manuais; os crons seguem comentados.
  - Os dois gravavam na branch `data` com grupos de concorrência diferentes e agora dividem `data-branch`.
  - O `|| echo "nothing to persist"` escondia falha de push e foi trocado por um `if`.
- **Branch `data`:** **não existe no remoto** (só `data/quotes-*`). Nenhum workflow rodou até o fim, então o histórico de cotações vive só no repo (`data/quotes/*.txt`) e na máquina local.

## 8. Métricas de bundle (kB minificado)

| Chunk | Antes | Depois |
|---|---|---|
| index (entrada) | 496,33 | 493,28 |
| Home (JourneyPage → HomePage) | 19,92 | 12,60 |
| Mapa (AtlasMap → WorldRouteMap) | 7,49 | 7,41 |
| AtlasPage / ExplorePanel | 2,89 / 24,99 | removidos |
| ExplorePage | 30,76 | 28,67 |
| PulsePage | 32,50 | 39,97 (escopo por trecho + bloco de pesquisa) |
| ItineraryPage | 54,62 | 24,22 (i18n 11,71, Chapters 5,96 e primitives 25,81 viraram chunks compartilhados) |
| FinancePage | — | 35,41 |
| AcquisitionsPage | — | 9,86 |
| PreferencesPage, charts, maplibre | 108,23 / 393,38 / 1 027,67 | 108,27 / 393,38 / 1 027,67 |
| CSS | 110,42 | 109,22 |

MapLibre (1 MB) e charts continuam em chunks preguiçosos: a Home só baixa o MapLibre quando o mapa monta.

## 9. Capturas
Estão em `screenshots/`, cada uma em desktop 1440 px e iPhone 14 Pro Max:
- Home, nos temas claro e escuro;
- Finanças: visão geral, transporte e cenário;
- Aquisições;
- Pulse;
- share.

## 10. Decisões em aberto (são suas; nada foi decidido aqui)
1. **F03 (BUD→PEK, 14/fev):** sem quem pague. O CA720 ainda não foi comprado. Continuam valendo as contingências de Pequim (data do voo × noites cobertas).
2. **C03, chegada do Dmitriy a Pequim:** o trecho de chegada é desconhecido, por isso o mapa mostra "não desenhado, de propósito".
3. **F07 (Moscou→Madri), F08 e a chegada a Madri (S12):**
   - F07 está provável e sem quem pague;
   - a chegada a Madri é desconhecida;
   - o roteamento do bilhete F08 precisa ser conferido (`verify_full_ticket_routing`).
4. **F04 (NKG→DYG):** sem quem pague. O único preço é referência histórica, que conta como projetado e nunca como disponibilidade.
5. **Hotéis sem escolha ou sem preço:** Budapeste, Zhangjiajie, Furong, Yangshuo, Shenzhen, Xangai e Moscou (18 linhas desconhecidas no total). Também faltam:
   - o pagamento do Shiguang;
   - Bolanting;
   - as recotações pendentes (`requires_requote`).
6. **T07 trem vs F05 voo (Shenzhen→Xangai):** os dois estão sem preço. A calculadora mostra que trocar um pelo outro não muda a parte conhecida.
7. **Trens:** as amostras de referência estão concentradas no pico do Ano Novo Chinês, então não servem como estimativa da data-alvo.
8. **F06 (PVG→SVO):** "Dmitriy paga" é **proposta**, marcada como tal.
9. **Exposição já existente:** `config/trip.json → fixed._source` contém o número do e-ticket, que já está no repositório público. Não foi propagado para Finanças (há teste para isso). Recomendo tirar do arquivo e reescrever o histórico, decisão sua.
10. **Upstash no Vercel:** sem as variáveis configuradas, as premissas não podem ser salvas em produção (só leitura, com aviso).
11. **Fila do coletor:**
    - Tem 2 pedidos antigos Singapura→Moscou vindos de `data/queue/requests.jsonl`, arquivo local e fora do git.
    - Tem itens "opportunity" Xangai→Moscou em 10–13/mar que não são datas do roteiro.
    - Não há destino excluído (CTU/HKG/BKK/Wangxian = 0).
12. **App vanilla em `public/`:** é servido por `trip.py serve` na raiz local. Foi mantido; aposentar ou não é sua escolha.

## 11. Rollback
- **Tudo:** `git checkout main`. A branch não foi mergeada nem publicada.
- **Uma fase:** `git revert <sha>` (commits em ordem):
  - `310102f` baseline;
  - `16cb94c` motor de custos;
  - `289e485` Home;
  - `490deda` Finanças/Aquisições/nav;
  - `5f3a059` escopo do Pulse;
  - `6b9c79e` remoção (o revert traz os 14 módulos de volta);
  - `79f7dae` includeFiles e CA720;
  - `47afee1` workflows;
  - `1f6aa61` e2e;
  - este relatório.
- **Premissas salvas:** documento `finance-assumptions:{user}` na tabela `app_state` (local) ou chave Upstash. Apagar o documento volta ao estado vazio. A base nunca dependeu delas.
- **Manifesto e dados:** não foram tocados. O overlay volta com `git checkout 1a82e68 -- config/itinerary/china_russia_2027.repo.json`.
