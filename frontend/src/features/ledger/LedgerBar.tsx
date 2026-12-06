import { useState } from 'react';
import { ChevronUp, Scale } from 'lucide-react';
import { Skeleton } from '@/components/ui/primitives';
import { Sheet } from '@/components/ui/Sheet';
import { useItinerary } from '@/services/api/itinerary';
import { Money } from '@/features/itinerary/HotelsMoney';
import { T, fmtMoney } from '@/features/itinerary/i18n';
import { H, useLang } from '@/features/home/i18n';

/**
 * Shell summary of the canonical ledger (replaces the old scenario budget). Shows the confirmed-bookings balance only — a real
 * commitment — and opens the four views kept apart (paid / confirmed / projected / ownership target). EUR base, manifest reference FX;
 * an unknown amount is shown as unknown, never as zero. Uses the same query cache as Home and /itinerary.
 */
export function LedgerBar({ compact = false }: { compact?: boolean }) {
  const q = useItinerary();
  const [lang] = useLang();
  const [open, setOpen] = useState(false);
  const L = q.data?.ledger;
  const v = L?.confirmed_commitments;
  const s = v?.settlement;
  const line = !v ? null : s ? `${s.from} → ${s.to} ${fmtMoney(s.amount, L!.base_currency, lang)}` : T.even[lang];
  return (
    <>
      <button onClick={() => setOpen(true)} disabled={!L} aria-haspopup="dialog" data-testid="ledger-bar"
        aria-label={`${H.ledger[lang]}: ${H.confirmed_view[lang]} ${line ?? '…'}. ${H.ledger_open[lang]}`}
        className={`w-full rounded-2xl border border-line bg-surface text-left shadow-sm ${compact ? 'px-4 py-2.5' : 'p-4'}`}>
        <div className={`flex gap-2 ${compact ? 'items-center justify-between' : 'flex-col items-start'}`}>
          <div className="min-w-0">
            <p className="eyebrow flex items-center gap-1"><Scale size={12} aria-hidden />{H.ledger[lang]}</p>
            {q.isError ? <p className="text-sm text-risk">{H.error[lang]}</p>
              : !v ? <Skeleton className="mt-1 h-6 w-32" />
                : <p className="num mt-0.5 truncate text-[15px] font-bold leading-tight">{line}</p>}
            {v && <p className="text-xs text-ink-2">{H.confirmed_view[lang]}{v.complete ? '' : ` · ${T.incomplete[lang].split(':')[0]}`}</p>}
          </div>
          <ChevronUp size={16} className="shrink-0 text-ink-2" aria-hidden />
        </div>
      </button>
      <Sheet open={open} onOpenChange={setOpen} title={H.ledger[lang]} description={H.ledger_base[lang]}>
        {q.data && <div data-testid="ledger-sheet"><Money it={q.data} lang={lang} share={false} /></div>}
      </Sheet>
    </>
  );
}
