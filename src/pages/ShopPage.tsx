import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { X } from 'lucide-react';
import ProductCard, { ProductSkeleton } from '../components/ProductCard';
import Stylist from '../components/Stylist';
import { api, type Product } from '../lib/api';
import { useSession } from '../lib/session';

const categories = [
  { value: 'all', label: 'Everything' },
  { value: 'shirts', label: 'Shirts' },
  { value: 't-shirts', label: 'T-shirts' },
  { value: 'bottoms', label: 'Bottoms' },
  { value: 'shoes', label: 'Shoes' },
];

const budgets = [
  { label: 'Any price', min: 0, max: 50000 },
  { label: 'Under ₹500', min: 0, max: 500 },
  { label: '₹500–1,500', min: 500, max: 1500 },
  { label: '₹1,500–3,000', min: 1500, max: 3000 },
  { label: '₹3,000+', min: 3000, max: 50000 },
];

/** Mirrors the backend's keyword categories so stylist results filter the same way. */
function inCategory(name: string, cat: string) {
  const n = name.toLowerCase();
  switch (cat) {
    case 'shirts':
      return n.includes('shirt') && !n.includes('t-shirt');
    case 't-shirts':
      return n.includes('t-shirt') || n.includes('tee');
    case 'bottoms':
      return ['pant', 'jean', 'trouser'].some((w) => n.includes(w));
    case 'shoes':
      return ['shoe', 'sneaker', 'boot'].some((w) => n.includes(w));
    default:
      return true;
  }
}

interface StylistResult {
  question: string;
  advice?: string;
  items: Product[];
}

export default function ShopPage() {
  const { userId, profileComplete } = useSession();
  const navigate = useNavigate();

  const [category, setCategory] = useState('all');
  const [budget, setBudget] = useState(budgets[0]);
  const [feed, setFeed] = useState<Product[]>([]);
  const [page, setPage] = useState(1);
  const [hasMore, setHasMore] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const [asking, setAsking] = useState(false);
  const [stylist, setStylist] = useState<StylistResult | null>(null);
  const reqId = useRef(0);

  const load = useCallback(
    async (nextPage: number) => {
      const id = ++reqId.current;
      setLoading(true);
      setError('');
      try {
        const data = await api.clothing({ page: nextPage, category, min: budget.min, max: budget.max, userId });
        if (id !== reqId.current) return;
        setFeed((prev) => (nextPage === 1 ? data.items : [...prev, ...data.items]));
        setHasMore(data.has_more);
        setPage(nextPage);
      } catch (e) {
        if (id === reqId.current) setError((e as Error).message);
      } finally {
        if (id === reqId.current) setLoading(false);
      }
    },
    [category, budget, userId],
  );

  useEffect(() => {
    if (!stylist) load(1);
  }, [load, stylist]);

  const ask = async (message: string, image: string | null) => {
    setAsking(true);
    setError('');
    try {
      const data = await api.stylist(message, image, userId);
      setStylist({ question: message || 'Your photo', advice: data.styling_advice, items: data.products ?? [] });
      window.scrollTo({ top: 0, behavior: 'smooth' });
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setAsking(false);
    }
  };

  const items = useMemo(() => {
    if (!stylist) return feed;
    return stylist.items.filter(
      (p) => inCategory(p.name || '', category) && p.price >= budget.min && p.price <= budget.max,
    );
  }, [stylist, feed, category, budget]);

  const tryOn = (item: Product) => navigate('/try-on', { state: { item } });
  const showSkeleton = (loading && page === 1 && !stylist) || asking;

  return (
    <div className="wrap pt-10 sm:pt-14">
      <header className="grid gap-8 lg:grid-cols-[1fr_1.15fr] lg:items-end [&>*]:min-w-0">
        <div>
          <p className="label">{stylist ? 'Stylist picks' : profileComplete ? 'Picked for you' : 'The edit'}</p>
          <h1 className="mt-3 text-4xl leading-tight tracking-tight sm:text-5xl">
            {stylist ? <>&ldquo;{stylist.question}&rdquo;</> : profileComplete ? 'Your edit, this week.' : 'What’s selling now.'}
          </h1>
          {!userId && !stylist && (
            <p className="mt-3 text-sm text-muted">
              <Link to="/register" className="text-ink underline underline-offset-4">
                Make a profile
              </Link>{' '}
              and this page tunes itself to your size, colours and budget.
            </p>
          )}
        </div>
        <Stylist busy={asking} onAsk={ask} />
      </header>

      {stylist?.advice && !asking && (
        <aside className="mt-8 grid gap-3 border-l-2 border-accent bg-accent-soft/60 py-4 pl-5 pr-4 sm:grid-cols-[8rem_1fr]">
          <p className="label pt-1 text-accent">Stylist note</p>
          <p className="whitespace-pre-line font-serif text-lg leading-relaxed">{stylist.advice}</p>
        </aside>
      )}

      <div className="sticky top-16 z-30 -mx-5 mt-10 border-b border-line bg-paper/95 px-5 backdrop-blur sm:-mx-8 sm:px-8">
        <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2 py-3">
          <div className="-mb-3 flex gap-5 overflow-x-auto [scrollbar-width:none]">
            {categories.map((c) => (
              <button
                key={c.value}
                onClick={() => setCategory(c.value)}
                className={`shrink-0 border-b-2 pb-3 text-sm transition-colors ${
                  category === c.value ? 'border-ink text-ink' : 'border-transparent text-muted hover:text-ink'
                }`}
              >
                {c.label}
              </button>
            ))}
          </div>
          <div className="flex items-center gap-3">
            <label className="label" htmlFor="budget">
              Budget
            </label>
            <select
              id="budget"
              className="rounded-full border border-line bg-surface px-3 py-1.5 text-sm focus:border-ink focus:outline-none"
              value={budget.label}
              onChange={(e) => setBudget(budgets.find((b) => b.label === e.target.value) ?? budgets[0])}
            >
              {budgets.map((b) => (
                <option key={b.label}>{b.label}</option>
              ))}
            </select>
            {stylist && (
              <button className="chip inline-flex items-center gap-1" onClick={() => setStylist(null)}>
                <X size={13} /> Clear search
              </button>
            )}
          </div>
        </div>
      </div>

      {error && (
        <div className="mt-8 flex flex-wrap items-center justify-between gap-3 rounded-md border border-danger/30 bg-danger/5 px-4 py-3 text-sm">
          <span className="text-danger">{error}</span>
          {!stylist && (
            <button className="btn-line px-4 py-1.5" onClick={() => load(1)}>
              Retry
            </button>
          )}
        </div>
      )}

      <section className="mt-8 grid grid-cols-2 gap-x-4 gap-y-10 sm:gap-x-6 md:grid-cols-3 lg:grid-cols-4" aria-busy={showSkeleton}>
        {showSkeleton
          ? Array.from({ length: 8 }, (_, i) => <ProductSkeleton key={i} />)
          : items.map((item, i) => <ProductCard key={`${item.link}-${i}`} item={item} onTryOn={tryOn} />)}
      </section>

      {!showSkeleton && !error && items.length === 0 && (
        <div className="py-20 text-center">
          <p className="font-serif text-2xl italic">Nothing in this corner.</p>
          <p className="mt-2 text-muted">Try another category or budget, or ask the stylist for something specific.</p>
        </div>
      )}

      {!stylist && hasMore && !error && feed.length > 0 && (
        <div className="mt-14 flex justify-center">
          <button className="btn-line px-8" disabled={loading} onClick={() => load(page + 1)}>
            {loading ? 'Loading…' : 'Show more'}
          </button>
        </div>
      )}
    </div>
  );
}
