export default function Footer() {
  return (
    <footer className="mt-24 border-t border-line">
      <div className="wrap flex flex-col gap-2 py-8 text-sm text-muted sm:flex-row sm:items-center sm:justify-between">
        <p>
          <span className="font-serif italic text-ink">wsmartbuy</span> · a personal project by{' '}
          <a className="underline underline-offset-4 hover:text-ink" href="https://harsh-pant.vercel.app" target="_blank" rel="noreferrer">
            Harsh Pant
          </a>
        </p>
        <p>Products and prices come live from Indian stores. Checkout happens on the store&rsquo;s own site.</p>
      </div>
    </footer>
  );
}
