import { useState } from 'react';
import { ArrowUpRight, Star } from 'lucide-react';
import { formatINR, type Product } from '../lib/api';

interface Props {
  item: Product;
  onTryOn: (item: Product) => void;
}

export default function ProductCard({ item, onTryOn }: Props) {
  const [broken, setBroken] = useState(!item.image);

  return (
    <article className="group">
      <div className="relative aspect-[3/4] overflow-hidden rounded-sm bg-line/40">
        {broken ? (
          <div className="flex h-full items-center justify-center p-4 text-center font-serif text-lg italic text-muted">
            {item.source}
          </div>
        ) : (
          <img
            src={item.image}
            alt={item.name}
            loading="lazy"
            decoding="async"
            referrerPolicy="no-referrer"
            onError={() => setBroken(true)}
            className="h-full w-full object-cover transition-transform duration-500 group-hover:scale-[1.03]"
          />
        )}
        <div className="absolute inset-x-2 bottom-2 flex gap-2 transition-all duration-200 sm:translate-y-2 sm:opacity-0 sm:group-hover:translate-y-0 sm:group-hover:opacity-100 sm:group-focus-within:translate-y-0 sm:group-focus-within:opacity-100">
          <button className="btn flex-1 bg-paper/95 py-2 text-ink hover:bg-paper" onClick={() => onTryOn(item)}>
            Try on
          </button>
          <a
            href={item.link}
            target="_blank"
            rel="noopener noreferrer"
            className="btn bg-ink px-3 py-2 text-paper hover:bg-accent"
            aria-label={`View ${item.name} at ${item.source}`}
          >
            <ArrowUpRight size={16} />
          </a>
        </div>
      </div>
      <p className="label mt-3 truncate">{item.source}</p>
      <h3 className="mt-1 line-clamp-2 font-sans text-sm leading-snug" title={item.name}>
        {item.name}
      </h3>
      <div className="mt-1.5 flex items-center gap-3 text-sm">
        <span className="font-medium">{formatINR(item.price)}</span>
        {!!item.rating && item.rating > 0 && (
          <span className="inline-flex items-center gap-1 text-xs text-muted">
            <Star size={12} className="fill-current" /> {item.rating.toFixed(1)}
            {!!item.reviews && <span>({item.reviews.toLocaleString('en-IN')})</span>}
          </span>
        )}
      </div>
    </article>
  );
}

export function ProductSkeleton() {
  return (
    <div aria-hidden>
      <div className="skeleton aspect-[3/4] rounded-sm" />
      <div className="skeleton mt-3 h-3 w-1/3 rounded" />
      <div className="skeleton mt-2 h-3.5 w-5/6 rounded" />
      <div className="skeleton mt-2 h-3.5 w-1/4 rounded" />
    </div>
  );
}
