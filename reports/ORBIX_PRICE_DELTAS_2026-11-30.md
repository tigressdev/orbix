# ORBIX — relatório de deltas de preço (todos os mapeados)

Gerado em 2026-11-30 a partir de `data/quotes/browser_quotes_*.txt` (8 dias de leitura: 11-09, 11-10, 11-11, 11-13, 11-14, 11-16, 11-28, 11-30). Preços em USD, só ida, Google Flights (mercado BR), menor preço observado por rota/data de voo em cada dia de leitura.

- Séries rota×data cotadas: **473**; com ≥2 leituras (delta calculável): **51**.
- Entre as séries com leituras confiáveis (a partir de 11-11): **21 caíram, 11 subiram, 4 iguais** (36 no total).
- 18 séries têm leitura de 09–10/nov, tratadas como suspeitas (ver seção final).

**Como ler:** *Δ total* = última − primeira leitura confiável; *Δ última leitura* = última − penúltima. Com 2–3 leituras por série, é indício de tendência, não prova. Não há previsão de preço aqui.

## 1. Subiram (ordenado por US$)

| Rota (aeroporto→cidade) | Data do voo | Histórico (menor preço por dia) | Δ total US$ | Δ % | Δ última leitura |
|---|---|---|---|---|---|
| MAD→Beijing | 2027-02-12 | 11-11 $566 → 11-28 $703 → 11-30 $732 | +166 | +29% | +29 |
| SVO→Beijing | 2027-02-16 | 11-13 $354 → 11-28 $402 | +48 | +14% | +48 |
| VKO→Belgrade | 2027-03-21 | 11-11 $274 → 11-28 $318 | +44 | +16% | +44 |
| VKO→Belgrade | 2027-03-17 | 11-14 $298 → 11-28 $319 | +21 | +7% | +21 |
| PVG→Moscow | 2027-03-10 | 11-13 $348 → 11-28 $367 | +19 | +5% | +19 |
| BEG→Madrid | 2027-03-18 | 11-13 $107 → 11-28 $122 | +15 | +14% | +15 |
| VKO→Istanbul | 2027-03-21 | 11-11 $155 → 11-28 $167 | +12 | +8% | +12 |
| VKO→Istanbul | 2027-03-20 | 11-11 $162 → 11-28 $168 | +6 | +4% | +6 |
| PKX→Moscow | 2027-03-10 | 11-13 $354 → 11-28 $357 | +3 | +1% | +3 |
| VKO→Istanbul | 2027-03-19 | 11-11 $127 → 11-28 $129 | +2 | +2% | +2 |
| PVG→Moscow | 2027-03-12 | 11-11 $366 → 11-28 $367 | +1 | +0% | +1 |

## 2. Caíram (ordenado por US$)

| Rota (aeroporto→cidade) | Data do voo | Histórico (menor preço por dia) | Δ total US$ | Δ % | Δ última leitura |
|---|---|---|---|---|---|
| SIN→Moscow | 2027-03-16 | 11-11 $463 → 11-28 $353 | -110 | -24% | -110 |
| SIN→Moscow | 2027-03-15 | 11-11 $463 → 11-28 $377 | -86 | -19% | -86 |
| MAD→Beijing | 2027-02-13 | 11-16 $607 → 11-28 $508 → 11-30 $553 | -54 | -9% | +45 |
| PKX→Shanghai | 2027-02-20 | 11-11 $146 → 11-28 $108 | -38 | -26% | -38 |
| PKX→Shanghai | 2027-02-17 | 11-13 $145 → 11-28 $107 | -38 | -26% | -38 |
| PKX→Shanghai | 2027-02-18 | 11-13 $145 → 11-28 $107 | -38 | -26% | -38 |
| PKX→Shanghai | 2027-02-22 | 11-11 $146 → 11-28 $113 | -33 | -23% | -33 |
| PKX→Shanghai | 2027-02-23 | 11-13 $142 → 11-28 $112 | -30 | -21% | -30 |
| PKX→Shanghai | 2027-02-19 | 11-11 $146 → 11-28 $118 | -28 | -19% | -28 |
| PVG→Moscow | 2027-03-16 | 11-11 $377 → 11-28 $355 | -22 | -6% | -22 |
| MAD→Beijing | 2027-02-14 | 11-14 $578 → 11-28 $372 → 11-30 $571 | -7 | -1% | +199 |
| VKO→Istanbul | 2027-03-17 | 11-16 $129 → 11-28 $124 | -5 | -4% | -5 |
| VKO→Belgrade | 2027-03-19 | 11-11 $275 → 11-28 $271 | -4 | -1% | -4 |
| VKO→Madrid | 2027-03-21 | 11-11 $238 → 11-28 $235 → 11-30 $234 | -4 | -2% | -1 |
| BEG→Madrid | 2027-03-19 | 11-11 $192 → 11-28 $189 | -3 | -2% | -3 |
| VKO→Madrid | 2027-03-18 | 11-11 $240 → 11-28 $238 | -2 | -1% | -2 |
| VKO→Madrid | 2027-03-20 | 11-11 $240 → 11-28 $239 → 11-30 $238 | -2 | -1% | -1 |
| VKO→Madrid | 2027-03-22 | 11-11 $240 → 11-28 $238 | -2 | -1% | -2 |
| VKO→Madrid | 2027-03-23 | 11-13 $240 → 11-28 $238 | -2 | -1% | -2 |
| BEG→Madrid | 2027-03-20 | 11-11 $96 → 11-28 $95 | -1 | -1% | -1 |
| VKO→Madrid | 2027-03-19 | 11-11 $239 → 11-28 $238 | -1 | -0% | -1 |

## 3. Estáveis (sem mudança entre primeira e última leitura)

| Rota (aeroporto→cidade) | Data do voo | Histórico (menor preço por dia) | Δ total US$ | Δ % | Δ última leitura |
|---|---|---|---|---|---|
| VKO→Istanbul | 2027-03-18 | 11-11 $129 → 11-28 $129 | +0 | +0% | +0 |
| PKX→Moscow | 2027-03-11 | 11-13 $355 → 11-28 $355 | +0 | +0% | +0 |
| PVG→Moscow | 2027-03-11 | 11-13 $367 → 11-28 $367 | +0 | +0% | +0 |
| VKO→Istanbul | 2027-03-22 | 11-16 $129 → 11-28 $129 | +0 | +0% | +0 |

## 4. Por rota (menor preço entre todas as datas de voo, por dia de leitura)

Atenção: o conjunto de datas cotadas muda de uma leitura para outra; este quadro mede o *piso* da rota, não a mesma data.

| Rota | Histórico do piso | Δ US$ | Δ % |
|---|---|---|---|
| SVO→Beijing | 11-13 $354 → 11-28 $402 | +48 | +14% |
| VKO→Belgrade | 11-11 $274 → 11-14 $298 → 11-16 $270 → 11-28 $271 → 11-30 $316 | +42 | +15% |
| TLV→Madrid | 11-11 $105 → 11-30 $140 | +35 | +33% |
| SAW→Madrid | 11-11 $101 → 11-13 $112 → 11-28 $109 → 11-30 $128 | +27 | +27% |
| MAD→Warsaw | 11-16 $59 → 11-30 $67 | +8 | +14% |
| DME→Belgrade | 11-28 $260 → 11-30 $267 | +7 | +3% |
| VKO→Beijing | 11-13 $416 → 11-28 $418 | +2 | +0% |
| PEK→Wuhan | 11-16 $232 → 11-30 $234 | +2 | +1% |
| PKX→Moscow | 11-13 $354 → 11-28 $355 | +1 | +0% |
| SIN→Shanghai | 11-13 $167 → 11-14 $168 | +1 | +1% |
| PKX→Xian | 11-14 $110 → 11-30 $111 | +1 | +1% |
| IST→Beijing | 11-13 $356 → 11-14 $356 → 11-16 $356 | +0 | +0% |
| VKO→Istanbul | 11-11 $127 → 11-16 $124 → 11-28 $124 → 11-30 $127 | +0 | +0% |
| BUD→Beijing | 11-13 $463 → 11-14 $436 → 11-16 $461 | -2 | -0% |
| BEG→Madrid | 11-11 $79 → 11-13 $89 → 11-14 $78 → 11-28 $95 → 11-30 $77 | -2 | -3% |
| SZX→Moscow | 11-11 $370 → 11-14 $368 → 11-16 $367 | -3 | -1% |
| VKO→Madrid | 11-11 $238 → 11-13 $239 → 11-14 $239 → 11-28 $235 → 11-30 $234 | -4 | -2% |
| XIY→Moscow | 11-11 $369 → 11-13 $367 → 11-14 $347 → 11-30 $364 | -5 | -1% |
| SIN→Shenzhen | 11-14 $182 → 11-30 $176 | -6 | -3% |
| PEK→Chengdu | 11-11 $126 → 11-30 $119 | -7 | -6% |
| MAD→Geneva | 11-16 $37 → 11-30 $29 | -8 | -22% |
| TFU→Shanghai | 11-11 $158 → 11-13 $148 → 11-14 $148 | -10 | -6% |
| PVG→Moscow | 11-11 $366 → 11-13 $348 → 11-28 $355 | -11 | -3% |
| WUH→Moscow | 11-11 $394 → 11-13 $368 → 11-14 $368 → 11-30 $383 | -11 | -3% |
| TFU→Moscow | 11-11 $369 → 11-13 $364 → 11-14 $364 → 11-30 $356 | -13 | -4% |
| KRK→Beijing | 11-14 $681 → 11-30 $665 | -16 | -2% |
| IST→Madrid | 11-11 $124 → 11-13 $107 → 11-14 $107 → 11-28 $96 → 11-30 $107 | -17 | -14% |
| SHA→Shenzhen | 11-16 $87 → 11-30 $70 | -17 | -20% |
| MAD→Prague | 11-16 $66 → 11-30 $44 | -22 | -33% |
| PKX→Shanghai | 11-11 $146 → 11-13 $142 → 11-14 $142 → 11-28 $107 | -39 | -27% |
| PRG→Beijing | 11-13 $547 → 11-14 $508 | -39 | -7% |
| ZAG→Beijing | 11-14 $592 → 11-30 $547 | -45 | -8% |
| MAD→Vienna | 11-16 $88 → 11-30 $39 | -49 | -56% |
| MAD→Belgrade | 11-16 $139 → 11-30 $89 | -50 | -36% |
| BEG→Beijing | 11-11 $498 → 11-14 $675 → 11-30 $418 | -80 | -16% |
| MAD→Shanghai | 11-13 $609 → 11-14 $526 | -83 | -14% |
| SIN→Moscow | 11-11 $463 → 11-13 $450 → 11-14 $450 → 11-28 $353 | -110 | -24% |
| VIE→Beijing | 11-13 $561 → 11-14 $438 | -123 | -22% |
| MAD→Beijing | 11-11 $566 → 11-14 $578 → 11-16 $607 → 11-28 $372 → 11-30 $397 | -169 | -30% |
| WAW→Beijing | 11-11 $651 → 11-14 $608 → 11-30 $472 | -179 | -27% |
| GVA→Beijing | 11-11 $874 → 11-14 $626 → 11-30 $564 | -310 | -35% |

## 5. Reversões (última leitura contraria a tendência anterior, ≥ US$ 20)

Séries em que o Δ total esconde um movimento recente forte em sentido oposto.

| Rota (aeroporto→cidade) | Data do voo | Histórico (menor preço por dia) | Δ total US$ | Δ % | Δ última leitura |
|---|---|---|---|---|---|
| MAD→Beijing | 2027-02-14 | 11-14 $578 → 11-28 $372 → 11-30 $571 | -7 | -1% | +199 |
| MAD→Beijing | 2027-02-13 | 11-16 $607 → 11-28 $508 → 11-30 $553 | -54 | -9% | +45 |

## 6. Leituras de 09–10/nov (suspeitas, fora dos rankings)

As leituras de 9/nov (e parte de 10/nov) mostram preços 5–10× maiores que as seguintes (ex.: Madrid→Pequim $2.892), compatíveis com página incompleta ou tarifa premium; o `CLAUDE.md` do projeto manda aceitar a página só com "N results returned". Ficam aqui por transparência, **não** como queda real.

| Rota (aeroporto→cidade) | Data do voo | Histórico (menor preço por dia) | Δ total US$ | Δ % | Δ última leitura |
|---|---|---|---|---|---|
| MAD→Beijing | 2027-02-13 | 11-09 $3365 → 11-16 $607 → 11-28 $508 → 11-30 $553 | -2812 | -84% | +45 |
| MAD→Beijing | 2027-02-12 | 11-09 $2892 → 11-10 $752 → 11-11 $566 → 11-28 $703 → 11-30 $732 | -2160 | -75% | +29 |
| SVO→Beijing | 2027-02-14 | 11-09 $2324 → 11-28 $439 | -1885 | -81% | -1885 |
| MAD→Istanbul | 2027-02-12 | 11-09 $707 → 11-16 $126 | -581 | -82% | -581 |
| MAD→Vienna | 2027-02-12 | 11-09 $492 → 11-16 $88 | -404 | -82% | -404 |
| IST→Beijing | 2027-02-15 | 11-09 $473 → 11-16 $356 | -117 | -25% | -117 |
| BUD→Beijing | 2027-02-15 | 11-09 $451 → 11-16 $461 | +10 | +2% | +10 |
| IST→Beijing | 2027-02-14 | 11-09 $422 → 11-16 $423 | +1 | +0% | +1 |
| SZX→Moscow | 2027-03-15 | 11-09 $370 → 11-10 $370 → 11-11 $370 | +0 | +0% | +0 |
| MAD→Prague | 2027-02-12 | 11-09 $367 → 11-16 $66 | -301 | -82% | -301 |
| SHA→Moscow | 2027-03-15 | 11-09 $359 → 11-10 $387 → 11-11 $377 | +18 | +5% | -10 |
| MAD→Budapest | 2027-02-13 | 11-09 $204 → 11-16 $31 | -173 | -85% | -173 |
| MAD→Budapest | 2027-02-12 | 11-09 $198 → 11-16 $36 | -162 | -82% | -162 |
| PKX→Shanghai | 2027-02-21 | 11-09 $132 → 11-10 $132 → 11-28 $113 | -19 | -14% | -19 |
| VKO→Istanbul | 2027-03-19 | 11-10 $128 → 11-11 $127 → 11-28 $129 | +1 | +1% | +2 |
| PVG→Singapore | 2027-02-28 | 11-09 $113 → 11-10 $113 | +0 | +0% | +0 |
| SHA→Shenzhen | 2027-03-02 | 11-09 $104 → 11-10 $104 | +0 | +0% | +0 |
| SAW→Madrid | 2027-03-23 | 11-10 $104 → 11-11 $104 | +0 | +0% | +0 |

## 7. Limitações
- Cada série tem poucas leituras; variação de 1–4 dólares é ruído.
- Mesmo código de aeroporto pode misturar blocos (ex.: VKO→Madrid é o bloco Moscou→Madrid).
- Preço do card do Google Flights, não da companhia; bagagem despachada não aparece nos rótulos.
- Nada aqui é previsão ou recomendação de compra; confirme no site da companhia.

