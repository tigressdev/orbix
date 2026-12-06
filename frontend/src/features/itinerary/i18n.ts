import type { Lang, Localized, Stay } from '@/services/api/itinerary';

/** UI strings for the Itinerary atlas. City names, status labels and image descriptions come from the API. */
export const T = {
  kicker: { en: 'Personal atlas · 2027', pt: 'Atlas pessoal · 2027', ru: 'Личный атлас · 2027' },
  lede: {
    en: 'From the elegance of Budapest to the lanterns of Nanjing, down the mountains of Hunan and Guangxi to the spring of the south, Shanghai and the Kremlin.',
    pt: 'Da elegância de Budapeste às lanternas de Nanquim, descendo as montanhas de Hunan e Guangxi até a primavera do sul, Xangai e o Kremlin.',
    ru: 'От элегантности Будапешта к фонарям Нанкина, через горы Хунани и Гуанси к весне юга, Шанхаю и Кремлю.',
  },
  locked: { en: 'Locked itinerary · only booking details remain open', pt: 'Roteiro fechado · só os detalhes de reserva seguem em aberto', ru: 'Маршрут утверждён · открыты только детали бронирования' },
  nav_route: { en: 'Route', pt: 'Percurso', ru: 'Маршрут' },
  nav_chapters: { en: 'Chapters', pt: 'Capítulos', ru: 'Главы' },
  nav_hotels: { en: 'Hotels', pt: 'Hotéis', ru: 'Отели' },
  nav_transport: { en: 'Transport', pt: 'Transportes', ru: 'Транспорт' },
  nav_money: { en: 'Helen × Dmitriy', pt: 'Helen × Dmitriy', ru: 'Хелен × Дмитрий' },
  nav_open: { en: 'Open items', pt: 'Pendências', ru: 'Открытые вопросы' },
  share: { en: 'Presentation view', pt: 'Versão para compartilhar', ru: 'Версия для показа' },
  back_full: { en: 'Back to the working view', pt: 'Voltar à versão de trabalho', ru: 'Вернуться к рабочей версии' },
  share_note: {
    en: 'Presentation view: no booking references, payment dates or price tracking. Hotel images are listing photos; landscapes are illustrations.',
    pt: 'Versão de apresentação: sem códigos de reserva, datas de pagamento nem rastreamento de preços. Fotos de hotel vêm dos anúncios; paisagens são ilustrações.',
    ru: 'Версия для показа: без номеров бронирований, дат оплаты и отслеживания цен. Фото отелей — из объявлений; пейзажи — иллюстрации.',
  },
  route_title: { en: 'The route', pt: 'O percurso', ru: 'Маршрут' },
  route_note: {
    en: 'Schematic map by approximate coordinates; lines show the order, not real tracks or air routes. Europe and China are drawn in separate frames.',
    pt: 'Mapa esquemático por coordenadas aproximadas; as linhas indicam a ordem, não trilhos nem rotas aéreas reais. Europa e China em quadros separados.',
    ru: 'Схема по приблизительным координатам; линии показывают порядок, а не реальные пути. Европа и Китай — в отдельных рамках.',
  },
  flight: { en: 'flight', pt: 'voo', ru: 'самолёт' },
  train: { en: 'train', pt: 'trem', ru: 'поезд' },
  road: { en: 'road', pt: 'estrada', ru: 'дорога' },
  probable: { en: 'probable / to choose', pt: 'provável / a escolher', ru: 'вероятно / выбрать' },
  compare_only: { en: 'train only as comparison', pt: 'trem só como comparação', ru: 'поезд — только для сравнения' },
  mountain_band: { en: 'mountain corridor', pt: 'corredor das montanhas', ru: 'горный коридор' },
  everyone: { en: 'Both', pt: 'Ambos', ru: 'Оба' },
  who: { en: 'Show the route of', pt: 'Mostrar o roteiro de', ru: 'Показать маршрут' },
  timeline: { en: 'Day by day', pt: 'Dia a dia', ru: 'По дням' },
  chapters: { en: 'Chapters of the journey', pt: 'Capítulos da viagem', ru: 'Главы путешествия' },
  ch_imperial: { en: 'Empire and tradition', pt: 'Império e tradição', ru: 'Империя и традиции' },
  ch_mountains: { en: 'Enchanted China', pt: 'A China encantada', ru: 'Сказочный Китай' },
  ch_spring_technology: { en: 'Spring and modernity', pt: 'Primavera e modernidade', ru: 'Весна и современность' },
  ch_finale: { en: 'Grand finale', pt: 'Grande final', ru: 'Большой финал' },
  ch_imperial_lede: {
    en: 'Budapest as the European prelude, Beijing as the entrance to imperial China, Nanjing for the Lantern Festival on 20 February.',
    pt: 'Budapeste como prólogo europeu, Pequim como entrada na China imperial, Nanquim para o Festival das Lanternas em 20 de fevereiro.',
    ru: 'Будапешт — европейский пролог, Пекин — вход в императорский Китай, Нанкин — Праздник фонарей 20 февраля.',
  },
  ch_mountains_lede: {
    en: 'One descending mountain chapter: the sandstone pillars of Zhangjiajie, the waterfall town of Furong, the stilt houses of Fenghuang and the karst river of Yangshuo.',
    pt: 'Um único capítulo descendo as montanhas: os pilares de arenito de Zhangjiajie, a vila da cachoeira de Furong, as casas sobre palafitas de Fenghuang e o rio cárstico de Yangshuo.',
    ru: 'Одна глава, спускающаяся с гор: песчаниковые столбы Чжанцзяцзе, город-водопад Фужун, дома на сваях Фэнхуана и карстовая река Яншо.',
  },
  ch_spring_technology_lede: {
    en: 'Guangzhou for the Conghua cherry blossoms and Cantonese food; Shenzhen for technology, skyline and electronics.',
    pt: 'Guangzhou para as cerejeiras de Conghua e a cozinha cantonesa; Shenzhen para tecnologia, skyline e eletrônicos.',
    ru: 'Гуанчжоу — сакура Цунхуа и кантонская кухня; Шэньчжэнь — технологии, небоскрёбы и электроника.',
  },
  ch_finale_lede: {
    en: 'Shanghai for the birthday on 14 March, Moscow as the Russian epilogue, and Madrid as the probable way home.',
    pt: 'Xangai para o aniversário em 14 de março, Moscou como epílogo russo e Madri como o provável caminho de volta.',
    ru: 'Шанхай — день рождения 14 марта, Москва — русский эпилог, Мадрид — вероятный путь домой.',
  },
  nights: { en: 'nights', pt: 'noites', ru: 'ночей' },
  night: { en: 'night', pt: 'noite', ru: 'ночь' },
  only: { en: 'only', pt: 'só', ru: 'только' },
  generated: { en: 'Illustration (AI)', pt: 'Ilustração (IA)', ru: 'Иллюстрация (ИИ)' },
  listing: { en: 'Listing photo', pt: 'Foto do anúncio', ru: 'Фото из объявления' },
  concept: { en: 'Concept, not this place', pt: 'Conceito, não é o local', ru: 'Концепт, не это место' },
  no_image: { en: 'No verified image yet', pt: 'Ainda sem imagem verificada', ru: 'Проверенного изображения пока нет' },
  hotel: { en: 'Hotel', pt: 'Hotel', ru: 'Отель' },
  hotels: { en: 'Hotels', pt: 'Hotéis', ru: 'Отели' },
  hotels_lede: {
    en: 'Listing photos are references from the booking sites, not proof of the room or of the current price. Payers of shortlisted hotels are the agreed split, still a proposal.',
    pt: 'As fotos são referências dos anúncios, não prova do quarto nem do preço atual. O pagador de hotel pré-selecionado é a divisão combinada, ainda uma proposta.',
    ru: 'Фото — ориентиры из объявлений, а не подтверждение номера или текущей цены. Плательщик для отелей из шорт-листа — согласованное распределение, пока предложение.',
  },
  to_choose: { en: 'To choose', pt: 'A escolher', ru: 'Выбрать' },
  pays: { en: 'pays', pt: 'paga', ru: 'платит' },
  proposed: { en: 'proposed', pt: 'proposta', ru: 'предложение' },
  payer_open: { en: 'payer to agree', pt: 'pagador a combinar', ru: 'плательщик не согласован' },
  solo: { en: 'not shared', pt: 'não dividido', ru: 'не делится' },
  requote: { en: 're-quote', pt: 'recotar', ru: 'пересчитать' },
  gift_kicker: { en: 'A special night · optional', pt: 'Uma noite especial · opcional', ru: 'Особая ночь · по желанию' },
  gift_title: { en: 'Hotel National, Kremlin view', pt: 'Hotel National, vista para o Kremlin', ru: '«Националь», вид на Кремль' },
  gift_body: {
    en: 'A possible gift from Dmitriy that Helen would love — never an obligation and never part of the shared balance.',
    pt: 'Um possível presente de Dmitriy que Helen gostaria de receber, sem obrigação e fora da divisão de custos.',
    ru: 'Возможный подарок от Дмитрия, о котором мечтает Хелен, — без обязательств и вне общего баланса.',
  },
  transport: { en: 'From city to city', pt: 'De cidade em cidade', ru: 'Из города в город' },
  flights_tracked: { en: 'Flights we are watching', pt: 'Voos em acompanhamento', ru: 'Отслеживаемые рейсы' },
  booked: { en: 'Already booked', pt: 'Já reservados', ru: 'Уже забронировано' },
  rail: { en: 'Trains', pt: 'Trens', ru: 'Поезда' },
  rail_lede: {
    en: 'China Railway sells tickets 15 days ahead (opening day T−14; release time to verify). Before that, times and fares are references only, and an empty search is never “sold out”.',
    pt: 'A ferrovia chinesa vende com 15 dias de antecedência (abre em T−14; confirmar o horário de liberação). Antes disso, horários e tarifas são só referência, e busca vazia nunca é “esgotado”.',
    ru: 'Билеты продаются за 15 дней (открытие T−14; время открытия уточнить). До этого время и цены — лишь ориентир, а пустой поиск никогда не означает «распродано».',
  },
  opens: { en: 'opens', pt: 'abre', ru: 'откроется' },
  sample: { en: 'reference sample date', pt: 'data de amostra', ru: 'дата образца' },
  reference: { en: 'Reference', pt: 'Referência', ru: 'Ориентир' },
  unverified: { en: 'unverified', pt: 'não verificado', ru: 'не проверено' },
  prices: { en: 'Price history', pt: 'Histórico de preços', ru: 'История цен' },
  money: { en: 'Helen × Dmitriy', pt: 'Helen × Dmitriy', ru: 'Хелен × Дмитрий' },
  money_lede: {
    en: 'Shared hotels are split 50/50. Four separate views: what has been paid, what is committed, what is about to be booked, and the agreed ownership target. Only the first two are real debts.',
    pt: 'Hotéis compartilhados se dividem 50/50. Quatro visões separadas: o que já foi pago, o que está comprometido, o que está para ser reservado e a meta de divisão combinada. Só as duas primeiras são dívida real.',
    ru: 'Общие отели делятся 50/50. Четыре отдельных взгляда: оплачено, обязательства, скоро бронируется и согласованная цель. Реальный долг — только первые два.',
  },
  v_actual_paid: { en: 'Paid', pt: 'Pago', ru: 'Оплачено' },
  v_confirmed_commitments: { en: 'Confirmed bookings', pt: 'Reservas confirmadas', ru: 'Подтверждённые брони' },
  v_projected_shared_costs: { en: 'About to be booked', pt: 'Em fechamento', ru: 'Скоро бронируется' },
  v_ownership_target: { en: 'Ownership target', pt: 'Meta de divisão', ru: 'Целевое распределение' },
  v_actual_paid_note: { en: 'Money that has left an account.', pt: 'Dinheiro que já saiu da conta.', ru: 'Деньги, которые уже списаны.' },
  v_confirmed_commitments_note: { en: 'Confirmed reservations, including payments due later.', pt: 'Reservas confirmadas, inclusive pagamentos futuros.', ru: 'Подтверждённые брони, включая будущие оплаты.' },
  v_projected_shared_costs_note: { en: 'Adds Bolanting (planned). Not a debt yet.', pt: 'Inclui o Bolanting (planejado). Ainda não é dívida.', ru: 'Добавляет Bolanting (план). Пока не долг.' },
  v_ownership_target_note: { en: 'Who books what, with old reference prices. A target, not a debt.', pt: 'Quem reserva o quê, com preços de referência antigos. Meta, não dívida.', ru: 'Кто что бронирует, по старым ценам. Цель, а не долг.' },
  owes: { en: 'owes', pt: 'deve a', ru: 'должен(на)' },
  would_owe: { en: 'would owe', pt: 'deveria a', ru: 'был(а) бы должен(на)' },
  even: { en: 'Even', pt: 'Quites', ru: 'Поровну' },
  nothing_paid: { en: 'Nothing paid yet', pt: 'Nada pago ainda', ru: 'Пока ничего не оплачено' },
  incomplete: { en: 'Incomplete: no price yet for', pt: 'Incompleto: ainda sem preço para', ru: 'Неполно: нет цены для' },
  deferred: { en: 'Payments still to happen', pt: 'Pagamentos ainda a acontecer', ru: 'Предстоящие платежи' },
  outside: { en: 'Outside the split', pt: 'Fora da divisão', ru: 'Вне раздела' },
  decide: { en: 'Open items', pt: 'Pendências reais', ru: 'Открытые вопросы' },
  contingencies: { en: 'If… then', pt: 'Se… então', ru: 'Если… то' },
  validation: { en: 'Consistency check', pt: 'Checagem de consistência', ru: 'Проверка согласованности' },
  unknown: { en: 'unknown', pt: 'desconhecido', ru: 'неизвестно' },
  per_person: { en: 'per person', pt: 'por pessoa', ru: 'на человека' },
  target: { en: 'target', pt: 'alvo', ru: 'цель' },
  lantern: { en: 'Lantern Festival', pt: 'Festival das Lanternas', ru: 'Праздник фонарей' },
  birthday: { en: 'Helen’s birthday', pt: 'Aniversário da Helen', ru: 'День рождения Хелен' },
  blossoms: { en: 'Conghua cherry blossoms (weather permitting)', pt: 'Cerejeiras de Conghua (se o clima ajudar)', ru: 'Сакура Цунхуа (если позволит погода)' },
  national_event: { en: 'Hotel National, optional gift', pt: 'Hotel National, presente opcional', ru: '«Националь», подарок по желанию' },
  door: { en: 'door to door', pt: 'porta a porta', ru: 'от двери до двери' },
  prepay: { en: 'prepayment required', pt: 'pré-pagamento obrigatório', ru: 'требуется предоплата' },
  cancel_win: { en: 'cancellation window (min)', pt: 'janela de cancelamento (min)', ru: 'окно отмены (мин)' },
  smoking: { en: 'smoking permitted in the property', pt: 'permite fumar no estabelecimento', ru: 'курение разрешено' },
  compare: { en: 'Shenzhen → Shanghai: flight or train', pt: 'Shenzhen → Xangai: avião ou trem', ru: 'Шэньчжэнь → Шанхай: самолёт или поезд' },
} satisfies Record<string, Record<Lang, string>>;
export type Key = keyof typeof T;

export const LANGS: Lang[] = ['pt', 'ru', 'en'];
const MONTHS: Record<Lang, string[]> = {
  en: ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'],
  pt: ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'],
  ru: ['янв', 'фев', 'мар', 'апр', 'мая', 'июн', 'июл', 'авг', 'сен', 'окт', 'ноя', 'дек'],
};
export const fmtDate = (iso: string | null | undefined, lang: Lang) => (iso ? `${Number(iso.slice(8, 10))} ${MONTHS[lang][Number(iso.slice(5, 7)) - 1]}` : '—');
export const fmtMoney = (v: string | number | null | undefined, ccy = 'EUR', lang: Lang = 'en') =>
  v == null ? T.unknown[lang] : `${ccy} ${Number(v).toLocaleString(lang === 'en' ? 'en' : lang === 'pt' ? 'pt-BR' : 'ru-RU', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
export const loc = (x: Localized | Partial<Record<'pt-BR' | 'ru-RU' | 'en', string>> | undefined, lang: Lang): string | undefined => {
  if (!x) return undefined;
  const r = x as Record<string, string | undefined>;
  return r[lang] ?? r[lang === 'pt' ? 'pt-BR' : lang === 'ru' ? 'ru-RU' : 'en'] ?? r.en;
};
export const cityName = (s: Pick<Stay, 'names' | 'destination'>, lang: Lang) => s.names?.[lang] ?? s.destination;
export const arr = (x: string | string[]) => (Array.isArray(x) ? x.join('/') : x);
export function useT(lang: Lang) {
  return (k: Key) => T[k][lang];
}

export const TONE: Record<string, 'good' | 'gold' | 'teal' | 'neutral' | 'risk' | 'lilac'> = {
  purchased: 'good', confirmed: 'good', reported_booked: 'good', planned: 'gold', pending: 'gold', shortlisted: 'gold', wishlist: 'lilac',
  undecided: 'risk', unbooked: 'neutral', probable_unbooked: 'neutral', open: 'neutral', not_yet_on_sale: 'neutral', unknown_until_verified: 'gold',
  on_sale: 'teal', limited: 'risk', sold_out: 'risk', probable_return: 'neutral',
};
