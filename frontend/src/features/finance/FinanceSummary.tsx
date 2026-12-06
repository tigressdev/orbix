import { Link } from 'react-router-dom';
import { Wallet } from 'lucide-react';
import { Card, Skeleton } from '@/components/ui/primitives';
import { useStudio } from '@/stores/studio';
import type { Lang } from '@/services/api/itinerary';
import { useFinance } from '@/services/api/finance';
import { F, PRIMARY, fmtA } from './i18n';

/** Compact Home card: each traveler's projected known cost in their own currency, plus how many items are still unpriced. Same query as /finances. */
export function FinanceSummary({ lang }: { lang: Lang }) {
  const viewOnly = useStudio((s) => s.viewOnly);
  const viewing = useStudio((s) => s.viewing);
  const q = useFinance(viewOnly ? viewing : null);
  return (
    <section aria-labelledby="fin-title" data-testid="home-finance">
      <div className="mb-2 flex items-baseline justify-between gap-2">
        <h2 id="fin-title" className="display flex items-center gap-2 text-2xl font-semibold"><Wallet size={18} aria-hidden />{F.title[lang]}</h2>
        <Link to="/finances" className="text-sm font-semibold text-teal">{F.view[lang]} →</Link>
      </div>
      {q.isLoading ? <Skeleton className="h-24" /> : q.error || !q.data ? <p className="text-sm text-risk">{F.error[lang]}</p> : (
        <Card className="grid grid-cols-2 gap-3 !py-3">
          {q.data.people.map((p) => {
            const pf = q.data!.per_person[p];
            const c = PRIMARY[p] ?? 'EUR';
            return (
              <div key={p} className="min-w-0">
                <p className="eyebrow">{p}</p>
                <p className="num truncate text-lg font-bold">{fmtA(pf.consumption.projected, c, lang)}</p>
                <p className="num text-xs text-ink-2">EUR {pf.consumption.projected.EUR ?? '?'} · {pf.unknown_items.length} {F.incomplete[lang]}</p>
              </div>
            );
          })}
          <p className="col-span-2 text-xs text-ink-2">{F.projected[lang]}</p>
        </Card>
      )}
    </section>
  );
}
