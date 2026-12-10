import { useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight } from 'lucide-react';
import { clsx } from 'clsx';
import { Card, Chip, ErrorNote, Skeleton } from '@/components/ui/primitives';
import { useItinerary, type AcqItem, type Itinerary, type Lang, type Leg } from '@/services/api/itinerary';
import { TONE, fmtDate } from '@/features/itinerary/i18n';
import { lineStatus } from '@/features/home/routeGeometry';
import { useLang } from '@/features/home/i18n';
import { LangToggle } from '@/features/home/LangToggle';
import { KIND_LABEL, NEXT_ACTION, REASON_LABEL, STATE_LABEL, flightAction, hotelAction, legDate, legRoute, observedText, priceText, railAction, type Action } from './model';

const A = {
  title: { en: 'Acquisitions', pt: 'Aquisições', ru: 'Покупки' },
  lede: { en: 'Everything the locked itinerary still needs bought or settled, with the latest evidence. An observed price is not live availability; a plan is not a booking.', pt: 'Tudo o que o roteiro travado ainda precisa comprar ou acertar, com a evidência mais recente. Preço observado não é disponibilidade; plano não é reserva.', ru: 'Всё, что ещё нужно купить или согласовать по зафиксированному маршруту, с последними данными. Наблюдённая цена — не наличие мест; план — не бронь.' },
  flights: { en: 'Flights', pt: 'Voos', ru: 'Перелёты' }, trains: { en: 'Trains', pt: 'Trens', ru: 'Поезда' }, hotels: { en: 'Hotels', pt: 'Hotéis', ru: 'Отели' }, exp: { en: 'Experiences', pt: 'Experiências', ru: 'Впечатления' },
  route: { en: 'Route', pt: 'Rota', ru: 'Маршрут' }, date: { en: 'Date', pt: 'Data', ru: 'Дата' }, status: { en: 'Status', pt: 'Status', ru: 'Статус' },
  latest: { en: 'Latest evidence', pt: 'Última evidência', ru: 'Последние данные' }, target: { en: 'Target', pt: 'Alvo', ru: 'Цель' }, next: { en: 'Next action', pt: 'Próxima ação', ru: 'Следующий шаг' },
  unknown: { en: 'unknown', pt: 'desconhecido', ru: 'неизвестно' }, open_only: { en: 'Open items only', pt: 'Só itens em aberto', ru: 'Только открытые' },
  opens: { en: 'sales open', pt: 'venda abre', ru: 'продажи с' }, payer: { en: 'Payer', pt: 'Quem paga', ru: 'Плательщик' }, none: { en: 'not defined', pt: 'não definido', ru: 'не определён' },
  explore: { en: 'Browse the experience catalogue', pt: 'Ver o catálogo de experiências', ru: 'Открыть каталог впечатлений' },
  exp_note: { en: 'Experiences in the itinerary (events and visits). Ideas and saved items live in Explore — they never change the itinerary.', pt: 'Experiências do roteiro (eventos e visitas). Ideias e itens salvos ficam em Explorar — nunca mudam o roteiro.', ru: 'Впечатления маршрута (события и визиты). Идеи и сохранённое — в разделе «Исследовать», маршрут они не меняют.' },
  queue: { en: 'Priority queue', pt: 'Fila de prioridade', ru: 'Очередь' }, calendar: { en: 'Rail sales calendar', pt: 'Calendário de venda de trens', ru: 'Календарь продаж ж/д' },
  history: { en: 'History', pt: 'Histórico', ru: 'История' },
  queue_note: { en: 'One ranked list across flights, trains, lodging and experiences, computed on the server from deadlines, gaps between confirmed bookings, demand peaks and supply. Not sorted by date.', pt: 'Uma lista única de voos, trens, hospedagem e experiências, calculada no servidor por prazos, lacunas entre reservas confirmadas, picos de demanda e oferta. Não é ordenada por data.', ru: 'Единый список перелётов, поездов, жилья и впечатлений, рассчитанный на сервере по срокам, разрывам между бронями, пикам спроса и наличию. Не по дате.' },
  due: { en: 'act by', pt: 'agir até', ru: 'до' }, deadline: { en: 'deadline', pt: 'prazo', ru: 'срок' }, all_p: { en: 'All', pt: 'Todas', ru: 'Все' },
  cal_note: { en: 'Sales open on the travel date minus 14 days (local time, Asia/Shanghai). The station release time is unverified until read on 12306. A reference sample never stands for availability on the target date.', pt: 'A venda abre na data da viagem menos 14 dias (hora local, Asia/Shanghai). O horário de liberação da estação só vale depois de lido no 12306. Amostra de referência nunca representa disponibilidade na data-alvo.', ru: 'Продажи открываются за 14 дней до поездки (местное время, Asia/Shanghai). Время открытия на вокзале не проверено, пока не прочитано на 12306. Эталонная выборка не означает наличие мест на нужную дату.' },
  opens_on: { en: 'Opens', pt: 'Abre', ru: 'Открытие' }, sale_time: { en: 'Station sale time', pt: 'Horário da estação', ru: 'Время вокзала' },
  unverified: { en: 'unverified', pt: 'não verificado', ru: 'не проверено' }, in_days: { en: 'days', pt: 'dias', ru: 'дн.' },
  hist_note: { en: 'Superseded acquisitions: kept as evidence, never collected or alerted again.', pt: 'Aquisições substituídas: guardadas como evidência, sem coleta nem alerta.', ru: 'Заменённые покупки: хранятся как свидетельство, без сбора и оповещений.' },
  superseded_by: { en: 'superseded by', pt: 'substituído por', ru: 'заменено на' },
  error: { en: 'The itinerary could not be loaded.', pt: 'Não foi possível carregar o roteiro.', ru: 'Не удалось загрузить маршрут.' },
} satisfies Record<string, Record<Lang, string>>;
type TabK = 'queue' | 'calendar' | 'flights' | 'trains' | 'hotels' | 'exp' | 'history';
const P_TONE = { P0: 'bad', P1: 'gold', P2: 'teal', P3: 'neutral' } as const;

/** One engine item: priority, state, next action (server text) and why. Used by Home and the queue tab. */
export function AcqRow({ a, lang, compact = false }: { a: AcqItem; lang: Lang; compact?: boolean }) {
  const when = a.deadline ?? a.act_by;
  return (
    <Card className="flex flex-col gap-1 !py-3" data-acq={a.id} data-priority={a.priority ?? ''} data-state={a.state}>
      <p className="flex flex-wrap items-baseline justify-between gap-2">
        <span className="flex min-w-0 flex-wrap items-baseline gap-2">{a.priority && <Chip tone={P_TONE[a.priority]}>{a.priority}</Chip>}
          <span className="font-semibold"><span className="num mr-2 text-ink-2">{a.id}</span>{a.title}{a.via?.length ? ` · via ${a.via.join(', ')}` : ''}</span></span>
        <span className="num text-sm text-ink-2">{KIND_LABEL[a.kind]?.[lang] ?? a.kind} · {a.date ? fmtDate(a.date, lang) : '—'}</span>
      </p>
      <p className="text-sm"><span className="font-medium">{a.next_action.text[lang]}</span></p>
      <p className="flex flex-wrap gap-x-3 text-xs text-ink-2">
        <span>{STATE_LABEL[a.state]?.[lang] ?? a.state.replace(/_/g, ' ')}</span>
        {when && <span className="num">{a.deadline ? A.deadline[lang] : A.due[lang]} {when.length > 10 ? when.replace('T', ' ') : fmtDate(when, lang)}</span>}
        {!compact && a.reasons.length > 0 && <span>{a.reasons.map((r) => REASON_LABEL[r]?.[lang] ?? r.replace(/_/g, ' ')).join(' · ')}</span>}
      </p>
    </Card>
  );
}

const ACTION_TONE: Partial<Record<Action['key'], 'gold' | 'risk' | 'teal' | 'neutral'>> = { below_target: 'gold', choose_hotel: 'risk', set_payer: 'risk', requote: 'risk', verify: 'risk', confirm_payment: 'gold', watch: 'teal', issue_ticket: 'risk' };

/** /acquisitions — flights, trains, hotels and experiences scoped to the canonical itinerary IDs. Read-only: buying happens on the carrier's site. */
export default function AcquisitionsPage() {
  const q = useItinerary();
  const [lang] = useLang();
  if (q.isLoading) return <div className="mx-auto flex max-w-6xl flex-col gap-4"><Skeleton className="h-24" /><Skeleton className="h-96" /></div>;
  if (q.error || !q.data) return <div className="mx-auto max-w-3xl"><p className="mb-2 font-semibold">{A.error[lang]}</p><ErrorNote error={q.error ?? 'no data'} onRetry={() => q.refetch()} /></div>;
  return <Acq it={q.data} lang={lang} />;
}

function Acq({ it, lang }: { it: Itinerary; lang: Lang }) {
  const [tab, setTab] = useState<TabK>('queue');
  const [pf, setPf] = useState<string | null>(null);
  const acq = it.acquisitions;
  const queued = acq.items.filter((a) => a.priority && (!pf || a.priority === pf));
  const [open, setOpen] = useState(true);
  const status = (s: string) => <Chip tone={TONE[s] ?? 'neutral'}>{it.labels[s]?.[lang] ?? s.replace(/_/g, ' ')}</Chip>;
  const act = (a: Action) => <Chip tone={ACTION_TONE[a.key] ?? 'neutral'}>{NEXT_ACTION[a.key][lang]}{a.detail ? ` · ${fmtDate(a.detail, lang)}` : ''}</Chip>;
  const legs = (kind: Leg['kind']) => it.legs.filter((l) => l.kind === kind && (!open || !['booked', 'reported'].includes(lineStatus(l)))).sort((a, b) => String(legDate(a)).localeCompare(String(legDate(b))));
  const rail = Object.fromEntries(it.rail.map((r) => [r.id, r]));
  const tabs: [TabK, number][] = [['queue', acq.items.filter((a) => a.priority).length], ['calendar', acq.rail_calendar.length], ['flights', legs('flight').length], ['trains', legs('rail').length], ['hotels', it.hotels.length], ['exp', it.experiences.length], ['history', it.superseded.length]];
  const th = 'px-3 py-2 font-medium';
  const legTable = (rows: Leg[], train: boolean) => (
    <Card className="overflow-x-auto p-0">
      <table className="w-full min-w-[860px] text-sm" data-testid={`acq-${train ? 'trains' : 'flights'}`}>
        <thead className="text-left text-xs text-ink-2"><tr><th className={th}>ID</th><th>{A.route[lang]}</th><th>{A.date[lang]}</th><th>{A.status[lang]}</th><th>{A.latest[lang]}</th><th>{A.target[lang]}</th><th className="px-3">{A.next[lang]}</th></tr></thead>
        <tbody>
          {rows.map((l) => {
            const latest = l.prices?.latest;
            const r = rail[l.id];
            return (
              <tr key={l.id} data-leg={l.id} className={clsx('border-t border-line align-top', l.comparison_only && 'text-ink-2')}>
                <td className="num px-3 py-2 text-xs font-semibold">{l.id}{l.priority && <span className="block font-normal text-ink-2">{l.priority}</span>}</td>
                <td>{legRoute(l, it.stays, lang)}<span className="block text-xs text-ink-2">{[l.preferred_flight ?? l.flight, l.preferred_train].filter(Boolean).join(' · ')}{l.comparison_only ? ` · ${it.labels.comparison_only?.[lang] ?? 'comparison'}` : ''}</span></td>
                <td className="num text-xs">{fmtDate(legDate(l), lang)}{l.date_range && l.date_range.end !== l.date_range.start ? ` → ${fmtDate(l.date_range.end, lang)}` : ''}</td>
                <td>{status(l.booking_status)}</td>
                <td className="num">{priceText(latest, lang, A.unknown[lang])}<span className="block text-xs text-ink-2">{latest ? `${it.labels[latest.kind]?.[lang] ?? latest.kind}${observedText(latest, lang) ? ` · ${observedText(latest, lang)}` : ''}` : ''}</span></td>
                <td className="num">{l.prices?.target ? priceText(l.prices.target, lang, A.unknown[lang]) : '—'}</td>
                <td className="px-3">{act(train ? railAction(r, l) : flightAction(l))}{train && r?.opens_on && <span className="block text-xs text-ink-2">{A.opens[lang]} {fmtDate(r.opens_on, lang)}</span>}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </Card>
  );
  return (
    <div className="mx-auto flex max-w-6xl flex-col gap-5" data-testid="acquisitions-page">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div className="max-w-2xl">
          <p className="eyebrow">{it.trip_id} · {it.version}</p>
          <h1 className="display mt-1 text-3xl font-semibold md:text-4xl">{A.title[lang]}</h1>
          <p className="mt-2 text-sm text-ink-2">{A.lede[lang]}</p>
        </div>
        <LangToggle />
      </header>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div role="tablist" aria-label={A.title[lang]} className="flex gap-1 overflow-x-auto border-b border-line">
          {tabs.map(([k, n]) => (
            <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)} data-testid={`acq-tab-${k}`}
              className={clsx('min-h-11 whitespace-nowrap border-b-2 px-3 text-sm font-semibold', tab === k ? 'border-ink text-ink' : 'border-transparent text-ink-2 hover:text-ink')}>
              {A[k][lang]} <span className="num text-xs text-ink-2">{n}</span>
            </button>
          ))}
        </div>
        {(tab === 'flights' || tab === 'trains') && <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={open} onChange={(e) => setOpen(e.target.checked)} />{A.open_only[lang]}</label>}
      </div>
      <div role="tabpanel">
        {tab === 'queue' && (
          <div className="flex flex-col gap-3" data-testid="acq-queue">
            <p className="text-sm text-ink-2">{A.queue_note[lang]}</p>
            <div role="group" aria-label="Priority" className="flex flex-wrap gap-1">
              {[null, 'P0', 'P1', 'P2', 'P3'].map((p) => <button key={p ?? 'all'} type="button" aria-pressed={pf === p} onClick={() => setPf(p)}
                className={clsx('min-h-9 rounded-full border px-3 text-sm font-semibold', pf === p ? 'border-ink bg-ink text-canvas' : 'border-line text-ink-2')}>{p ?? A.all_p[lang]} <span className="num text-xs opacity-70">{p ? acq.counts[p] ?? 0 : ''}</span></button>)}
            </div>
            <ol className="flex flex-col gap-2">{queued.map((a) => <li key={a.id}><AcqRow a={a} lang={lang} /></li>)}</ol>
          </div>
        )}
        {tab === 'calendar' && (
          <div className="flex flex-col gap-3">
            <p className="text-sm text-ink-2">{A.cal_note[lang]}</p>
            <Card className="overflow-x-auto p-0">
              <table className="w-full min-w-[720px] text-sm" data-testid="acq-calendar">
                <thead className="text-left text-xs text-ink-2"><tr><th className={th}>ID</th><th>{A.route[lang]}</th><th>{A.date[lang]}</th><th>{A.opens_on[lang]}</th><th>{A.sale_time[lang]}</th><th className="px-3">{A.status[lang]}</th></tr></thead>
                <tbody>
                  {acq.rail_calendar.map((r) => (
                    <tr key={r.id} data-rail={r.id} className={clsx('border-t border-line align-top', r.comparison_only && 'text-ink-2')}>
                      <td className="num px-3 py-2 text-xs font-semibold">{r.id}</td>
                      <td>{r.origin} → {r.destination}</td>
                      <td className="num text-xs">{fmtDate(r.travel_date, lang)}</td>
                      <td className="num text-xs">{r.opens_on ? fmtDate(r.opens_on, lang) : A.unknown[lang]}{r.days_until_open != null && r.days_until_open > 0 ? <span className="block text-ink-2">{r.days_until_open} {A.in_days[lang]}</span> : null}</td>
                      <td className="text-xs">{r.sale_time_verified && r.sale_time_local ? `${r.sale_time_local} (${r.timezone})` : `${A.unverified[lang]} · ${r.timezone}`}</td>
                      <td className="px-3 text-xs">{it.labels[r.state]?.[lang] ?? r.state.replace(/_/g, ' ')}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Card>
          </div>
        )}
        {tab === 'history' && (
          <div className="flex flex-col gap-2" data-testid="acq-history">
            <p className="text-sm text-ink-2">{A.hist_note[lang]}</p>
            {it.superseded.map((h) => (
              <Card key={`${h.id}-${h.product}`} className="!py-3 text-sm" data-superseded={h.product}>
                <p className="font-semibold"><span className="num mr-2 text-ink-2">{h.id}</span>{h.product} · {h.origin.join('/')} → {h.destination.join('/')}{h.preferred_date ? ` · ${fmtDate(h.preferred_date, lang)}` : ''}</p>
                <p className="text-xs text-ink-2">{STATE_LABEL.historical_superseded![lang]} · {A.superseded_by[lang]} {h.superseded_by} · {fmtDate(h.superseded_on, lang)}</p>
              </Card>
            ))}
          </div>
        )}
        {tab === 'flights' && legTable(legs('flight'), false)}
        {tab === 'trains' && legTable(legs('rail'), true)}
        {tab === 'hotels' && (
          <Card className="overflow-x-auto p-0">
            <table className="w-full min-w-[760px] text-sm" data-testid="acq-hotels">
              <thead className="text-left text-xs text-ink-2"><tr><th className={th}>ID</th><th>{A.hotels[lang]}</th><th>{A.date[lang]}</th><th>{A.status[lang]}</th><th>{A.payer[lang]}</th><th>{A.latest[lang]}</th><th className="px-3">{A.next[lang]}</th></tr></thead>
              <tbody>
                {it.hotels.map((h) => {
                  const p = h.prices?.[0];
                  return (
                    <tr key={h.id} data-hotel={h.id} className="border-t border-line align-top">
                      <td className="num px-3 py-2 text-xs font-semibold">{h.id}<span className="block font-normal text-ink-2">{h.stay}</span></td>
                      <td><span className="font-semibold">{h.city}</span> · {h.name ?? A.unknown[lang]}</td>
                      <td className="num text-xs">{fmtDate(h.checkin, lang)} → {fmtDate(h.checkout, lang)}</td>
                      <td>{status(h.booking_status)}{h.payment_status && <span className="block text-xs text-ink-2">{h.payment_status}</span>}</td>
                      <td className="text-xs">{h.payer ?? (h.possible_gift_from ? `♦ ${h.possible_gift_from}` : A.none[lang])}</td>
                      <td className="num">{p?.native.amount != null ? `${p.native.currency} ${p.native.amount}` : A.unknown[lang]}<span className="block text-xs text-ink-2">{p ? it.labels[p.kind]?.[lang] ?? p.kind : ''}</span></td>
                      <td className="px-3">{act(hotelAction(h))}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </Card>
        )}
        {tab === 'exp' && (
          <div className="flex flex-col gap-3" data-testid="acq-exp">
            <p className="text-sm text-ink-2">{A.exp_note[lang]}</p>
            <ul className="grid gap-2 md:grid-cols-2">
              {it.experiences.map((e) => (
                <li key={e.id}><Card className="flex items-start justify-between gap-2 py-3">
                  <div><p className="font-semibold">{e.name ?? e.event ?? e.id}</p><p className="text-xs text-ink-2">{e.city} · {e.date ? fmtDate(e.date, lang) : e.date_range ? `${fmtDate(e.date_range[0], lang)} → ${fmtDate(e.date_range[1], lang)}` : '—'}</p></div>
                  {e.program_status && <Chip>{e.program_status}</Chip>}
                </Card></li>
              ))}
            </ul>
            <Link to="/explore" className="inline-flex min-h-11 items-center gap-1.5 text-sm font-semibold text-teal">{A.explore[lang]}<ArrowRight size={14} aria-hidden /></Link>
          </div>
        )}
      </div>
    </div>
  );
}
