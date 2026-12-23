import { useEffect, useRef, useState, type ReactNode } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { ArrowUpRight, Download, Loader2, RotateCcw, Upload, X } from 'lucide-react';
import { api, fileToJpeg, formatINR, stripDataUrl, type ClothType, type Product } from '../lib/api';

const POLL_MS = 2500;
const MAX_WAIT_MS = 4 * 60 * 1000;

const CLOTH_TYPES: { value: ClothType; label: string }[] = [
  { value: 'upper', label: 'Top' },
  { value: 'lower', label: 'Bottom' },
  { value: 'overall', label: 'Full outfit' },
];

/** Best guess from the product name; the visitor can change it. */
function guessClothType(name?: string): ClothType {
  const n = (name ?? '').toLowerCase();
  if (/\b(jeans|pants?|trousers?|skirt|shorts|joggers?|leggings|palazzo|chinos)\b/.test(n)) return 'lower';
  if (/\b(dress|gown|jumpsuit|saree|sari|co-?ord|kurta set|lehenga|anarkali)\b/.test(n)) return 'overall';
  return 'upper';
}

function Panel({ n, title, children }: { n: string; title: string; children: ReactNode }) {
  return (
    <div>
      <div className="mb-3 flex items-baseline gap-3">
        <span className="font-serif text-2xl italic text-accent">{n}</span>
        <h2 className="text-xl">{title}</h2>
      </div>
      <div className="relative aspect-[4/5] overflow-hidden rounded-sm border border-line bg-surface md:aspect-[3/4]">{children}</div>
    </div>
  );
}

function Drop({ label, hint, onFile }: { label: string; hint: string; onFile: (f: File) => void }) {
  const ref = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  return (
    <button
      type="button"
      className={`flex h-full w-full flex-col items-center justify-center gap-3 p-6 text-center transition-colors ${
        over ? 'bg-accent-soft' : 'hover:bg-paper'
      }`}
      onClick={() => ref.current?.click()}
      onDragOver={(e) => {
        e.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => {
        e.preventDefault();
        setOver(false);
        const f = e.dataTransfer.files?.[0];
        if (f) onFile(f);
      }}
    >
      <Upload size={22} className="text-muted" />
      <span className="text-sm font-medium">{label}</span>
      <span className="max-w-[14rem] text-xs leading-relaxed text-muted">{hint}</span>
      <input
        ref={ref}
        type="file"
        accept="image/*"
        hidden
        onChange={(e) => {
          const f = e.target.files?.[0];
          e.target.value = '';
          if (f) onFile(f);
        }}
      />
    </button>
  );
}

function ClearButton({ onClick, label }: { onClick: () => void; label: string }) {
  return (
    <button onClick={onClick} aria-label={label} className="absolute right-2 top-2 rounded-full bg-paper/95 p-1.5 text-ink shadow hover:bg-paper">
      <X size={14} />
    </button>
  );
}

export default function TryOnPage() {
  const location = useLocation();
  const picked = (location.state as { item?: Product } | null)?.item ?? null;

  const [item, setItem] = useState<Product | null>(picked);
  const [clothType, setClothType] = useState<ClothType>(() => guessClothType(picked?.name));
  const [person, setPerson] = useState<string | null>(null);
  const [garment, setGarment] = useState<string | null>(null); // uploaded garment (data URL)
  const [result, setResult] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [error, setError] = useState('');
  const cancelled = useRef(false);

  useEffect(() => () => void (cancelled.current = true), []);

  useEffect(() => {
    if (!busy) return;
    const start = Date.now();
    const t = setInterval(() => setElapsed(Math.round((Date.now() - start) / 1000)), 1000);
    return () => clearInterval(t);
  }, [busy]);

  const load = (setter: (v: string) => void) => async (f: File) => {
    try {
      setError('');
      setResult(null);
      setter(await fileToJpeg(f, 1024, 0.9));
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const garmentSrc = garment ?? item?.image ?? null;
  const ready = !!person && !!garmentSrc && !busy;

  const run = async () => {
    if (!person || !garmentSrc) return;
    setBusy(true);
    setError('');
    setResult(null);
    try {
      const started = await api.startTryOn({
        person_image: stripDataUrl(person),
        ...(garment ? { garment_image: stripDataUrl(garment) } : { garment_url: item!.image }),
        garment_desc: item?.name?.slice(0, 120) || 'top',
        cloth_type: clothType,
      });
      if (started.result_image) {
        setResult(`data:image/jpeg;base64,${started.result_image}`);
        return;
      }
      const deadline = Date.now() + MAX_WAIT_MS;
      while (!cancelled.current && Date.now() < deadline) {
        await new Promise((r) => setTimeout(r, POLL_MS));
        const s = await api.tryOnStatus(started.job_id!);
        if (s.result_image) {
          setResult(`data:image/jpeg;base64,${s.result_image}`);
          return;
        }
        if (s.status === 'FAILED' || s.status === 'CANCELLED' || s.status === 'TIMED_OUT') {
          throw new Error('The try-on model could not process these photos. Try a clearer, front-facing photo.');
        }
      }
      if (!cancelled.current) throw new Error('The try-on took too long. Try once more in a minute.');
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="wrap pt-10 sm:pt-14">
      <p className="label">Virtual fitting room</p>
      <h1 className="mt-3 max-w-2xl text-4xl leading-tight tracking-tight sm:text-5xl">See it on you before you buy it.</h1>
      <p className="mt-3 max-w-xl text-muted">
        Use a well-lit, front-facing photo with your arms slightly away from your body. wsmartbuy only passes your
        photo to the try-on model and doesn&rsquo;t keep a copy.
      </p>

      <div className="mt-10 grid gap-8 md:grid-cols-3">
        <Panel n="01" title="You">
          {person ? (
            <>
              <img src={person} alt="Your photo" className="h-full w-full object-cover" />
              <ClearButton label="Remove your photo" onClick={() => setPerson(null)} />
            </>
          ) : (
            <Drop label="Add your photo" hint="Drop a photo here or click to choose. Full or half body works best." onFile={load(setPerson)} />
          )}
        </Panel>

        <Panel n="02" title="The piece">
          {garmentSrc ? (
            <>
              <img
                src={garmentSrc}
                alt={item?.name ?? 'Garment'}
                referrerPolicy="no-referrer"
                className="h-full w-full object-cover"
              />
              <ClearButton
                label="Choose a different piece"
                onClick={() => {
                  setGarment(null);
                  setItem(null);
                }}
              />
            </>
          ) : (
            <Drop
              label="Add a garment"
              hint="Upload a product photo, or pick something from the shop."
              onFile={load(setGarment)}
            />
          )}
        </Panel>

        <Panel n="03" title="The fit">
          {result ? (
            <img src={result} alt="Try-on result" className="h-full w-full object-contain" />
          ) : busy ? (
            <div className="flex h-full flex-col items-center justify-center gap-3 p-6 text-center">
              <Loader2 className="animate-spin text-accent" />
              <p className="text-sm font-medium">Fitting… {elapsed}s</p>
              <p className="max-w-[14rem] text-xs leading-relaxed text-muted">
                Usually under a minute. If someone else is trying something on, you’re next in line.
              </p>
            </div>
          ) : (
            <div className="flex h-full items-center justify-center p-6 text-center font-serif text-lg italic text-muted">
              Your result appears here.
            </div>
          )}
        </Panel>
      </div>

      {item && !garment && (
        <div className="mt-6 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm">
          <span className="label">Trying on</span>
          <span className="line-clamp-1 max-w-md">{item.name}</span>
          <span className="text-muted">
            {item.source} · {formatINR(item.price)}
          </span>
        </div>
      )}

      <div className="mt-6 flex flex-wrap items-center gap-2" role="radiogroup" aria-label="What are you trying on?">
        <span className="label mr-2">Trying on a</span>
        {CLOTH_TYPES.map((c) => (
          <button
            key={c.value}
            role="radio"
            aria-checked={clothType === c.value}
            className={clothType === c.value ? 'chip chip-on' : 'chip'}
            onClick={() => setClothType(c.value)}
            disabled={busy}
          >
            {c.label}
          </button>
        ))}
      </div>

      {error && <p className="mt-6 rounded-md border border-danger/30 bg-danger/5 px-4 py-3 text-sm text-danger">{error}</p>}

      <div className="mt-8 flex flex-wrap items-center gap-3">
        <button className="btn-ink px-7 py-3" disabled={!ready} onClick={run}>
          {busy ? <Loader2 size={16} className="animate-spin" /> : null}
          {busy ? 'Fitting' : result ? 'Run again' : 'Try it on'}
        </button>
        {result && (
          <a className="btn-line" href={result} download="wsmartbuy-try-on.jpg">
            <Download size={15} /> Save image
          </a>
        )}
        {item && (
          <a className="btn-line" href={item.link} target="_blank" rel="noopener noreferrer">
            View at {item.source} <ArrowUpRight size={15} />
          </a>
        )}
        {(person || result) && !busy && (
          <button
            className="btn-quiet"
            onClick={() => {
              setPerson(null);
              setResult(null);
              setError('');
            }}
          >
            <RotateCcw size={14} /> Start over
          </button>
        )}
        {!garmentSrc && (
          <Link to="/shop" className="btn-quiet underline underline-offset-4">
            Pick from the shop
          </Link>
        )}
      </div>
    </div>
  );
}
