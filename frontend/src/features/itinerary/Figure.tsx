import { useState } from 'react';
import { ImageOff, Sparkles, Store } from 'lucide-react';
import { clsx } from 'clsx';
import type { Img, Lang } from '@/services/api/itinerary';
import { T, loc } from './i18n';

/** One registry image: responsive (srcset/sizes), lazy, with intrinsic size to avoid layout shift, localized alt text, and a visible
 *  provenance badge so an AI illustration is never mistaken for a photo and a listing photo never for proof of the booked room. */
export function Figure({ img, lang, sizes = '(min-width: 1024px) 50vw, 100vw', className, imgClass, eager = false, concept = false }: {
  img: Img | null | undefined; lang: Lang; sizes?: string; className?: string; imgClass?: string; eager?: boolean; concept?: boolean;
}) {
  const [broken, setBroken] = useState(false);
  if (!img || broken) {
    return (
      <div className={clsx('grid place-items-center bg-[linear-gradient(145deg,#193942,#64877c)] text-center text-[#f7e7c4]', className)} data-testid="img-missing">
        <span className="flex items-center gap-2 px-4 text-sm"><ImageOff size={16} aria-hidden />{T.no_image[lang]}</span>
      </div>
    );
  }
  const badge = concept || img.role === 'concept_only'
    ? { icon: Sparkles, text: T.concept[lang], tone: 'bg-[#4a2c2a]/85' }
    : img.generated ? { icon: Sparkles, text: T.generated[lang], tone: 'bg-[#172e36]/80' } : { icon: Store, text: T.listing[lang], tone: 'bg-[#8a6d3b]/85' };
  const Icon = badge.icon;
  const alt = loc(img.alt, lang) ?? '';
  return (
    <figure className={clsx('relative m-0 overflow-hidden', className)}>
      <img src={img.src} srcSet={img.srcset} sizes={img.srcset ? sizes : undefined} width={img.width} height={img.height} alt={alt}
        loading={eager ? 'eager' : 'lazy'} decoding="async" onError={() => setBroken(true)} data-kind={img.kind}
        className={clsx('block h-full w-full object-cover', imgClass)} />
      <span className={clsx('absolute left-2 top-2 inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-semibold text-white backdrop-blur-sm', badge.tone)}>
        <Icon size={11} aria-hidden />{badge.text}
      </span>
    </figure>
  );
}
