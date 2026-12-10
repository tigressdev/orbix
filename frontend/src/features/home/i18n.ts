import { useSyncExternalStore } from 'react';
import type { Lang } from '@/services/api/itinerary';

/** Shared language preference for the itinerary surfaces (Home, Itinerary, Acquisitions, ledger). Default Portuguese. */
const KEY = 'orbix.lang';
const subs = new Set<() => void>();
const read = (): Lang => { try { const v = localStorage.getItem(KEY); return v === 'en' || v === 'ru' || v === 'pt' ? v : 'pt'; } catch { return 'pt'; } };
export function setLang(l: Lang) { try { localStorage.setItem(KEY, l); } catch { /* private mode: keep in memory only */ } subs.forEach((f) => f()); }
export function useLang(): [Lang, (l: Lang) => void] {
  const lang = useSyncExternalStore((f) => { subs.add(f); return () => subs.delete(f); }, read, () => 'pt' as Lang);
  return [lang, setLang];
}

export const H = {
  eyebrow: { en: 'Locked itinerary', pt: 'Roteiro travado', ru: 'Маршрут утверждён' },
  manifest: { en: 'manifest', pt: 'manifesto', ru: 'манифест' },
  map_label: { en: 'World map of the itinerary', pt: 'Mapa-múndi do roteiro', ru: 'Карта маршрута' },
  both: { en: 'Both', pt: 'Ambos', ru: 'Оба' },
  show_for: { en: 'Show the route of', pt: 'Mostrar o roteiro de', ru: 'Показать маршрут' },
  compare_toggle: { en: 'Show the Shenzhen → Shanghai train (comparison only)', pt: 'Mostrar o trem Shenzhen → Xangai (só comparação)', ru: 'Показать поезд Шэньчжэнь → Шанхай (только сравнение)' },
  legend: { en: 'Legend', pt: 'Legenda', ru: 'Легенда' },
  l_flight: { en: 'Flight', pt: 'Voo', ru: 'Перелёт' },
  l_rail: { en: 'Train', pt: 'Trem', ru: 'Поезд' },
  l_road: { en: 'Road', pt: 'Estrada', ru: 'Дорога' },
  s_booked: { en: 'Ticket confirmed', pt: 'Bilhete confirmado', ru: 'Билет подтверждён' },
  s_reported: { en: 'Reported purchased', pt: 'Compra informada', ru: 'Покупка сообщена' },
  s_pending: { en: 'Route fixed · ticket not bought', pt: 'Rota fixa · bilhete não comprado', ru: 'Маршрут задан · билет не куплен' },
  s_probable: { en: 'Probable', pt: 'Provável', ru: 'Вероятно' },
  s_comparison: { en: 'Comparison only', pt: 'Só comparação', ru: 'Только сравнение' },
  schematic: { en: 'Lines are schematic connections, not flight paths or rail tracks.', pt: 'As linhas são ligações esquemáticas, não rotas de voo nem traçado de trilhos.', ru: 'Линии схематичны: это не трассы полётов и не железнодорожные пути.' },
  no_webgl: { en: 'This browser cannot draw the interactive map (WebGL is off). The day-by-day list below has the same route.', pt: 'Este navegador não desenha o mapa interativo (WebGL desligado). A lista dia a dia abaixo tem o mesmo roteiro.', ru: 'Браузер не может показать карту (WebGL выключен). Тот же маршрут — в списке ниже.' },
  geo_failed: { en: 'Country outlines unavailable; routes and stops still shown.', pt: 'Contornos dos países indisponíveis; rotas e paradas continuam visíveis.', ru: 'Границы стран недоступны; маршрут и остановки показаны.' },
  loading_map: { en: 'Loading map…', pt: 'Carregando o mapa…', ru: 'Загрузка карты…' },
  unknown_arrival: { en: 'arrival unknown', pt: 'chegada desconhecida', ru: 'прибытие неизвестно' },
  no_inbound: { en: 'no known inbound leg', pt: 'sem trecho de chegada conhecido', ru: 'нет известного прибытия' },
  not_placed: { en: 'not placed on the map', pt: 'fora do mapa (local não conhecido)', ru: 'не показано на карте' },
  unresolved: { en: 'Not drawn, on purpose', pt: 'Não desenhado, de propósito', ru: 'Не показано намеренно' },
  timeline: { en: 'Day by day', pt: 'Dia a dia', ru: 'По дням' },
  acquisitions: { en: 'Next acquisitions', pt: 'Próximas compras', ru: 'Ближайшие покупки' },
  all_acq: { en: 'All acquisitions', pt: 'Todas as compras', ru: 'Все покупки' },
  decisions: { en: 'Outstanding decisions', pt: 'Decisões pendentes', ru: 'Нерешённые вопросы' },
  open_itinerary: { en: 'Open the itinerary', pt: 'Abrir o roteiro', ru: 'Открыть маршрут' },
  anchors: { en: 'Purchased anchors', pt: 'Âncoras compradas', ru: 'Купленные якоря' },
  next_leg: { en: 'Next leg', pt: 'Próximo trecho', ru: 'Следующий отрезок' },
  hotels: { en: 'Hotels', pt: 'Hotéis', ru: 'Отели' },
  close: { en: 'Close', pt: 'Fechar', ru: 'Закрыть' },
  observed: { en: 'observed', pt: 'observado', ru: 'наблюдалось' },
  no_price: { en: 'no observed price', pt: 'sem preço observado', ru: 'цена не наблюдалась' },
  opens: { en: 'sales open', pt: 'vendas abrem', ru: 'продажа с' },
  error: { en: 'The itinerary could not be loaded.', pt: 'Não foi possível carregar o roteiro.', ru: 'Не удалось загрузить маршрут.' },
  events: { en: 'Moments', pt: 'Momentos', ru: 'События' },
  ledger: { en: 'Helen × Dmitriy', pt: 'Helen × Dmitriy', ru: 'Хелен × Дмитрий' },
  ledger_open: { en: 'Open the four balances', pt: 'Ver os quatro saldos', ru: 'Открыть четыре баланса' },
  ledger_base: { en: 'Base EUR · manifest reference FX', pt: 'Base EUR · câmbio de referência do manifesto', ru: 'База EUR · курс из манифеста' },
  confirmed_view: { en: 'Confirmed bookings', pt: 'Reservas confirmadas', ru: 'Подтверждённые брони' },
  chrono: { en: 'Chronological route', pt: 'Rota em ordem cronológica', ru: 'Маршрут по порядку' },
  chrono_note: { en: 'Every drawn leg sorted by its local travel date. Dates of unbooked legs are the planned ones.', pt: 'Cada trecho desenhado, pela data local de viagem. Trechos não comprados mostram a data planejada.', ru: 'Все отрезки по местной дате поездки. Для некупленных — плановая дата.' },
  focus: { en: 'Map focus', pt: 'Foco do mapa', ru: 'Масштаб карты' },
  focus_all: { en: 'Whole journey', pt: 'Viagem inteira', ru: 'Весь маршрут' },
  focus_china: { en: 'China', pt: 'China', ru: 'Китай' },
  focus_mountains: { en: 'Mountain corridor', pt: 'Corredor das montanhas', ru: 'Горный коридор' },
  also_start: { en: 'also the start of the journey', pt: 'também o início da viagem', ru: 'также начало поездки' },
  s_authorized: { en: 'Paid · ticket not issued yet', pt: 'Pago · bilhete ainda não emitido', ru: 'Оплачено · билет ещё не выписан' },
  l_transit: { en: 'Connection (no overnight)', pt: 'Conexão (sem pernoite)', ru: 'Пересадка (без ночёвки)' },
  map_error: { en: 'The map base could not be loaded.', pt: 'Não foi possível carregar a base do mapa.', ru: 'Не удалось загрузить основу карты.' },
  retry: { en: 'Try again', pt: 'Tentar de novo', ru: 'Повторить' },
  chapters: { en: 'Chapters on the map', pt: 'Capítulos no mapa', ru: 'Главы на карте' },
  prev_ch: { en: 'Previous chapter', pt: 'Capítulo anterior', ru: 'Предыдущая глава' },
  next_ch: { en: 'Next chapter', pt: 'Próximo capítulo', ru: 'Следующая глава' },
  atlas_keys: { en: 'Arrow keys move between stops; Enter opens one.', pt: 'Setas passam de uma parada a outra; Enter abre.', ru: 'Стрелки — между остановками; Enter — открыть.' },
  flat_note: { en: 'Flat map (Mercator, Natural Earth outlines). Lines are schematic connections, not flight paths or rail tracks.', pt: 'Mapa plano (Mercator, contornos Natural Earth). As linhas são ligações esquemáticas, não rotas de voo nem traçado de trilhos.', ru: 'Плоская карта (Меркатор, границы Natural Earth). Линии схематичны: не трассы полётов и не ж/д пути.' },
} satisfies Record<string, Record<Lang, string>>;
