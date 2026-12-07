# Contexto do projeto (para Claude Code / CoWork)

Otimizador de voos para a viagem de Helen: fev–mar/2027, MAD → China (Pequim primeiro) → Moscou → Madri.
Responda em português. Dados reais de preço só vêm de providers; nunca invente tarifas.

## Fatos fixos (ver config/trip.json → fixed)
GRU→MAD CA898 chega 11/fev 22:35; MAD→GRU CA897 sai 25/mar 22:30 (não endossável). MAD→BUD FR6713 12/fev 06:00 (Plus, 20 kg) comprado em 02/12/2026
(`fixed.purchased_segments`). O resto está aberto: ver `config/procurement.json`.

## Decisões já tomadas (não reabrir)
- A Rússia VAI acontecer (volta da China, em março) e é prioridade: Moscou é cidade obrigatória. Não sugerir "plano B sem Rússia".
- 14/mar (aniversário) é dia sem voo. Contexto completo e resumido em docs/CONTEXT.md.

## Comandos
`python trip.py serve` (localhost:8765) · `python trip.py import <arquivo>` · `python trip.py outbound` · `python trip.py demo` · `python -m unittest discover -s tests` · `python trip.py plan|run|build|report|alert`

## Itinerário canônico (desde 2026-12-05)
`config/itinerary/china_russia_2027.json` é a fonte de verdade do rastreamento ativo (`trip.json → tracking_source`); motor em
`src/flightintel/itinerary/`, tela `/itinerary`, docs em docs/ITINERARY_MANIFEST.md. Excluídos: Chengdu, Hong Kong, Bangkok, Wangxian Valley
(`trip.py itinerary audit` falha se aparecerem em busca ativa). Reserva confirmada nunca é sobrescrita por oferta; preço observado
nunca é disponibilidade ao vivo. O bloco abaixo (master_plan) é o plano anterior, mantido como histórico.
Desde 2026-12-06 o manifesto é schema 2.0 (`itinerary_locked`), guardado byte a byte: não editar; o que o repo precisa a mais vai no overlay
`china_russia_2027.repo.json` (v1 em `config/itinerary/archive/`). Imagens: registro `frontend/public/images/orbix/assets.json`, sem gerar
imagens novas. `/itinerary/share` é a versão para o Dmitriy (sem códigos de reserva nem pagamentos). Saldo em 4 visões (pago / confirmado /
projetado / meta) — meta não é dívida; Hotel National é presente opcional, fora da divisão. Trem antes da janela = só amostra de referência
(`data/rail/reference_samples.jsonl`), nunca copiada para a data-alvo. Relatório: reports/ORBIX_ITINERARY_V2_2026-12-06.md.
ORBIX 3.1 (2026-12-06, branch feature/orbix-itinerary-first-cleanup): Home `/` = mapa do manifesto (sem descoberta); nav Home ·
Itinerary · Acquisitions · Pulse · Finances (More no cabeçalho/rodapé); `/atlas` redireciona. Finanças: motor único `itinerary/costs.py`
(ver docs/ITINERARY_MANIFEST.md → Finanças); desconhecido nunca vira zero; finanças nunca no share. Relatório: reports/orbix-3.1/.
Kit 2026-12-07 (reports/orbix-upgrade-2026-12-07/): manifesto trocado byte a byte (anterior em archive/…v2-2026-12-06.json); 4 hotéis
confirmados (Anjia pagto agendado, Shiguang e Shile pagto desconhecido, Bolanting pago). Ledger BRL/EUR/RUB pelo câmbio do snapshot
(`costs.accommodation_ledger`, pivô BRL; `validate` confere com `financial_ledger.snapshot`); nenhuma visão é dívida, equalização é
ilustrativa. Agenda de 42 dias PT/RU em `journey_daily.pt_ru.json` (EN mostra o PT com aviso; nunca entra no agendador). Home: rota
cronológica + foco China/corredor das montanhas. CA720 HUF 162.000 classe T = observado e rejeitado no checkout, nunca tarifa executável.

## Roteiro anterior (config/trip.json → master_plan.stops, superseded)
Madri (11/fev) → Budapeste 12–14/fev (2 noites, obrigatória) → CA720 14/fev → Pequim 15–19/fev → Nanjing 19–21/fev (Festival das Lanternas) →
Sul da China 21/fev–08/mar (flexível, poucas bases) → Xangai 08–16/mar (2 adultos, aniversário 14/mar) → PVG→SVO 16/mar (pago pelo Dmitriy) →
Moscou ~16–22/mar (hospedada) → SVO→CMN→MAD (Royal Air Maroc) chegando até 24/mar → CA897 25/mar. Singapura fora por padrão.
Âncoras só mudam com aprovação explícita da usuária. Os `stages[]` antigos continuam para a coleta de preços.

## Studio (interface)
`python trip.py serve` → http://localhost:8765. Front sem build (módulos ES + CSS); estado central em `web/js/store.js`; custos SEMPRE calculados
no servidor por caminho (`Explorer.summary/metrics`), nunca somados no cliente. Não inventar preços, companhias ou bagagem: dado ausente = "unknown".
Aniversário (14/mar) protegido por padrão; Rússia obrigatória (`required_cities`). Edite `config/cities.json` para textos/notas de interesse.

Quali-T (decisão 2026-12-02): política pessoal em `config/profiles/qualit_personal.json`, motor `intel/quality.py`, plano em `config/trip.json →
master_plan.stops` + `config/procurement.json`. UI (desde 3.1): Home mostra o manifesto (o Journey e `/api/intel/plan` saíram do app React; a rota continua no backend); Flight Concierge em `/more/concierge`
(`/api/intel/concierge`). Sacred Atlas, Scenarios/Compare e Insights foram removidos (commit 8a509c4 guarda a versão anterior).

Descoberta de rotas (2.2): `src/flightintel/discovery.py` (datas viáveis por propagação, candidatos com estado observed/stale/missing/
temporally_blocked/research_only/confirmed) e `scheduler.py` (prioridade P=0,35U+0,25V+0,20O+0,10R+0,10F). Fila: `python tools/fare_collector.py queue`;
pedidos do app em `data/queue/requests.jsonl` (local, fora do git). Destino sem tarifa observada nunca é reservável. Coleta pelo Codex: docs/CODEX_FARE_COLLECTION.md.

## Login e deploy
Dois usuários (helen = owner, demetrio): hashes PBKDF2 em `config/users.local.json` (git-ignored) ou env `FI_USERS`; nunca gravar senhas em texto.
Cada um escreve só no próprio estado; o outro apenas lê (servidor impõe). Deploy no Vercel: ver docs/DEPLOY_VERCEL.md. Cotações = `data/quotes/*.txt` (memória);
`python scripts/build_data.py` regenera `data/deploy/quotes.sqlite` e `data/precomputed/insights.json`. Hospedagem: Moscou = regra "hospedado, custo zero" (config lodging_usd.hosted).

## Dados reais hoje
Sem chave SerpApi: as cotações vêm de leituras manuais do Google Flights (mercado BR, `gl=br`) em `data/quotes/browser_quotes_*.txt`,
importadas como provider `browser` (vencem em 7 dias: releia e reimporte). Ao ler o Google Flights, só aceitar a página quando
aparecer "N results returned" (antes disso os preços estão incompletos). Arquivos: browser_quotes_2026-11-09{,_return,_china_singapore}.txt.

## Regras de trabalho
- Python stdlib apenas, a menos que o usuário peça. SQLite em `data/` (ignorado pelo git; histórico real vive na branch `data`).
- Dados sintéticos (`provider=fixture`) ficam em `data/demo.sqlite` e nunca entram no ranking real.
- Nunca commitar chaves (`SERPAPI_KEY`, Telegram) nem dados do bilhete (passaporte, cartão).
- Não comprar nem preencher formulários de reserva; o usuário reserva no site da companhia.
- Mudou regra de itinerário? Atualize `tests/test_itineraries.py`.

## Próximos passos sugeridos
1. Usuário define dias em Moscou e quanto tempo quer em Pequim (`stay_rules_hours`) e se quer usar toda a janela até 25/mar.
2. Criar conta SerpApi (checar plano/cota) e rodar `trip.py run` de verdade; ajustar `stages` ao orçamento.
3. Provider de descoberta barata (Travelpayouts) antes do SerpApi — ver docs/PROVIDERS.md.
4. Repo privado no GitHub, secrets, rodar o workflow manualmente (cria a branch `data`).
5. Alerta no Telegram (bot + chat id) e, depois, camada de IA para pedidos em linguagem natural.
