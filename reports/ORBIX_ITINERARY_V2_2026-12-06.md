# ORBIX — manifesto v2 travado + kit de imagens (2026-12-06)

Continua `ORBIX_ITINERARY_REFACTOR_2026-12-05.md`, na mesma branch `feature/orbix-itinerary-2027`. **Nada commitado nem mergeado.**

## O que mudou
| Área | Mudança | Arquivos |
|---|---|---|
| Manifesto | v2 (schema 2.0, `itinerary_locked`) guardado byte a byte; v1 arquivado; overlay do repo com o que o v2 não traz | `config/itinerary/china_russia_2027.json`, `china_russia_2027.repo.json`, `archive/…v1-2026-12-05.json` |
| Motor | carga v2 + overlay; validação de chegada desconhecida, hóspedes, hotel indefinido, contingências C01–C04, conferência do ledger; ledger em 4 visões; trem com amostra de referência; registro de imagens | `src/flightintel/itinerary/{manifest,validate,ledger,rail,assets,view,pricing,cli}.py` |
| API | `GET /api/intel/itinerary/share` (lista branca, sem identificadores privados) | `webapp.py`, `intel/api.py`, `cli.py` |
| Imagens | kit extraído em `frontend/public/images/orbix/` (`assets.json` = registro); recortes de anúncio em `derived/`; variantes `.720.webp` | `frontend/public/images/orbix/*`, `vercel.json` |
| Frontend | Atlas editorial: capa, mapa cronológico Budapeste→Moscou (+ Madri provável), capítulos com o corredor de montanha em destaque, cards de hotel com foto de anúncio, Hotel National como presente opcional, 4 visões de dinheiro, trens por referência/disponibilidade, versão para compartilhar; PT/RU/EN; imagens responsivas com lazy loading e texto alternativo por idioma | `frontend/src/features/itinerary/*`, `services/api/itinerary.ts`, `App.tsx` |
| Journey/More | link "Itinerary manifest · 6 Dec 2026"; plano anterior só é montado quando o `<details>` é aberto; Atlas ganhou entrada em **More** (saiu da barra mobile para dar lugar ao Itinerary) | `JourneyPage.tsx`, `MorePage.tsx` |
| Testes | 58 testes do manifesto (mapeamento de schema, imagens, share, contingências, amostra de trem, visões do ledger); e2e `itinerary.spec.ts`; `journeys.spec.ts` agora abre o "Exploration workspace" antes de "Explore next" e espera Itinerary na barra mobile | `tests/test_itinerary_manifest.py`, `frontend/e2e/*.spec.ts` |

## Validação
- `python -m unittest discover -s tests`: **283 OK**.
- `tsc` limpo · `vitest` **33 OK** · `vite build` OK.
- `trip.py itinerary validate|audit|assets|rail`: exit 0 (0 erros, 8 avisos, 13 não verificados); `migrate`: sem mudanças.
- Ledger reproduz a projeção do manifesto: confirmadas Helen 108,35 € → Dmitriy deve 54,18 €; projetadas H 108,35 / D 77 → 15,68 €;
  meta H 183,35 / D 166 → 8,68 € (incompleta: Yangshuo e Shenzhen sem preço); pago: 0.
- Imagens: todos os caminhos do registro respondem 200 com tipo imagem; 25 imagens no desktop, nenhuma quebrada, todas com alt; mobile 375 px sem
  overflow (inclusive em RU na versão para compartilhar).
- Playwright completo: **36 passaram, 4 pulados, 4 falharam** — os mesmos 2 testes em desktop e iPhone, ambos **pré-existentes** (também falham com a
  `JourneyPage` do HEAD, e `discovery.py` não foi alterado):
  - `moscow stays visible…`: o card de Moscou a partir de Madri aparece como "No date fits" (sem preço), não "Moscow, from $…" — depende das cotações locais.
  - `Russia first is opt-in…`: o texto vem como "Order: first BEIJING, SHANGHAI" (chave da cidade) e o teste espera "Beijing" (nome) — `discovery.py:150` usa a chave.

## Pendências e inconsistências (não resolvidas)
1. **C03** — voo de chegada do Dmitriy e data de encontro desconhecidos.
2. **C01/C02** dependem da data do F03; **C04** depende do F07 (noites em Madri; rota do CA897 não verificada).
3. Hotéis indefinidos: Budapeste, Zhangjiajie, Furong, Xangai, Moscou 16–19; pagador nulo nos compartilhados.
4. Shiguang: status de pagamento desconhecido. Bolanting: fechando hoje.
5. Recotar: Hidden Brook (2 noites), Elaine e Xipa (3 noites).
6. Fenghuang: pré-pagamento, janela de cancelamento de 30 min, permite fumar.
7. D3969 não verificado. F05 × T07 sem preços; porta-a-porta do T07 usa o limite inferior.
8. **Trem**: as datas de amostra (T01 29/jan … T07 1/fev) caem na corrida do Ano-Novo Chinês (6/fev/2027) — referência enviesada.
   `user_reported_visible_through` 03/fev contradiz a regra T−14 (hoje a janela alcança ~20/dez).
9. Pagador do F06 (Dmitriy) vem só do plano anterior.
10. Traslados renumerados X02/X03 → X03/X04 porque o manifesto reusou X02; `H_MOSCOW_01` mudou de sentido (National virou `H_MOSCOW_NATIONAL`).
11. Madri sem imagem verificada (placeholder); Fenghuang usa o recorte do anúncio porque a imagem do kit é só conceito.
12. Capturas de anúncio recortadas para esconder preços antigos.
13. O log de observações ganhou 4 leituras do CA720 pelo coletor agendado (05/12 23:02, 06/12 06:01 e 07:05) — não por esta sessão.
14. As imagens somam ~9 MB ao repositório.
15. `procurement.json`, Concierge, Pulse e a descoberta (Explore next) ainda leem o plano anterior.
16. A barra mobile trocou Atlas por Itinerary; Atlas continua no desktop e em **More**.

## Antes de commitar
Sugestão: dois commits — (1) WIP da branch de dados que já estava pendente (coletor, CA720, log de observações); (2) este refactor.
Nenhuma chave nem dado de bilhete nos arquivos. Não mergear antes da validação.
