import { Link } from 'react-router-dom';
import { ArrowRight } from 'lucide-react';
import hero from '../assets/person-shopping.webp';

const steps = [
  {
    n: '01',
    title: 'Tell it your taste',
    body: 'A two-minute profile covers fit, colours, budget and where you are going. Skip it and you still get what is selling now.',
  },
  {
    n: '02',
    title: 'Ask the stylist',
    body: 'Describe what you need, or upload a photo of something you like. You get a short styling note and live picks from Indian stores.',
  },
  {
    n: '03',
    title: 'Try it on first',
    body: 'Pick any item and add a photo of yourself. A diffusion model shows the garment on you before you open the store.',
  },
];

const stack = [
  ['Styling notes', 'Gemma 4 12B, running on my own GPU'],
  ['Live catalogue', 'Google Shopping results for India via Serper'],
  ['Virtual try-on', 'FASHN VTON 1.5 diffusion model, running on my own GPU'],
  ['Profiles', 'Flask API with MongoDB'],
];

export default function LandingPage() {
  return (
    <>
      <section className="wrap grid items-center gap-10 pb-20 pt-12 md:grid-cols-[1.15fr_1fr] md:pt-20">
        <div className="animate-rise">
          <p className="label">AI shopping assistant · India</p>
          <h1 className="mt-5 text-5xl leading-[1.02] tracking-tight sm:text-6xl lg:text-7xl">
            Dress for the day you&rsquo;re <em className="text-accent">actually</em> having.
          </h1>
          <p className="mt-6 max-w-md text-lg leading-relaxed text-muted">
            Tell wsmartbuy what you need. It finds pieces from stores you already use, explains why they work, and lets
            you see them on yourself first.
          </p>
          <div className="mt-9 flex flex-wrap items-center gap-3">
            <Link to="/shop" className="btn-ink px-6 py-3">
              Browse the edit <ArrowRight size={16} />
            </Link>
            <Link to="/register" className="btn-line px-6 py-3">
              Make it personal
            </Link>
          </div>
          <p className="mt-4 text-sm text-muted">No account needed to browse or try on.</p>
        </div>
        <figure className="relative mx-auto w-full max-w-sm md:max-w-none">
          <img
            src={hero}
            alt="A shopper looking through a clothing rail"
            width={417}
            height={626}
            fetchPriority="high"
            className="aspect-[4/5] w-full rounded-sm object-cover object-top"
          />
          <figcaption className="absolute -bottom-5 left-5 right-5 rounded-sm border border-line bg-surface px-4 py-3 text-sm shadow-[0_12px_30px_-18px_rgba(25,23,20,.45)] sm:left-auto sm:right-[-1.25rem] sm:max-w-[16rem]">
            <span className="label block">Stylist note</span>
            <span className="mt-1 block font-serif text-base italic leading-snug">
              &ldquo;Bottle green reads sharp in daylight. Pair it with ecru and keep the tote.&rdquo;
            </span>
          </figcaption>
        </figure>
      </section>

      <section className="border-y border-line bg-surface">
        <div className="wrap grid gap-10 py-16 md:grid-cols-3">
          {steps.map((s) => (
            <div key={s.n}>
              <p className="font-serif text-4xl italic text-accent">{s.n}</p>
              <h2 className="mt-3 text-2xl">{s.title}</h2>
              <p className="mt-2 leading-relaxed text-muted">{s.body}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="wrap grid gap-10 pt-20 md:grid-cols-[1fr_1.4fr]">
        <div>
          <p className="label">Under the hood</p>
          <h2 className="mt-4 text-4xl leading-tight">Four services, one fitting room.</h2>
        </div>
        <dl className="divide-y divide-line border-y border-line">
          {stack.map(([k, v]) => (
            <div key={k} className="grid grid-cols-[9rem_1fr] gap-4 py-4 text-sm sm:grid-cols-[11rem_1fr]">
              <dt className="font-medium">{k}</dt>
              <dd className="text-muted">{v}</dd>
            </div>
          ))}
        </dl>
      </section>
    </>
  );
}
