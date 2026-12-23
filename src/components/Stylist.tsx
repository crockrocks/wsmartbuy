import { useRef, useState } from 'react';
import { ArrowRight, ImagePlus, Loader2, X } from 'lucide-react';
import { fileToJpeg } from '../lib/api';

const presets = ['Linen shirts for a beach wedding', 'Office wear under ₹2,000', 'Sneakers that go with everything', 'Monsoon-proof outfits'];

interface Props {
  busy: boolean;
  onAsk: (message: string, image: string | null) => void;
}

export default function Stylist({ busy, onAsk }: Props) {
  const [text, setText] = useState('');
  const [image, setImage] = useState<string | null>(null);
  const [imgError, setImgError] = useState('');
  const fileRef = useRef<HTMLInputElement>(null);

  const submit = (message: string) => {
    if (busy || (!message.trim() && !image)) return;
    onAsk(message.trim(), image);
    setText('');
    setImage(null);
  };

  return (
    <div className="min-w-0 rounded-md border border-line bg-surface p-2 shadow-[0_10px_30px_-24px_rgba(25,23,20,.5)]">
      <form
        className="flex items-center gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          submit(text);
        }}
      >
        <button
          type="button"
          className="btn-quiet h-10 w-10 shrink-0 px-0"
          onClick={() => fileRef.current?.click()}
          aria-label="Add a photo"
          title="Add a photo of something you like"
        >
          <ImagePlus size={18} />
        </button>
        <input
          ref={fileRef}
          type="file"
          accept="image/*"
          hidden
          onChange={async (e) => {
            const f = e.target.files?.[0];
            e.target.value = '';
            if (!f) return;
            try {
              setImgError('');
              setImage(await fileToJpeg(f, 768));
            } catch (err) {
              setImgError((err as Error).message);
            }
          }}
        />
        {image && (
          <span className="relative shrink-0">
            <img src={image} alt="Your reference" className="h-10 w-10 rounded object-cover" />
            <button
              type="button"
              onClick={() => setImage(null)}
              className="absolute -right-1.5 -top-1.5 rounded-full bg-ink p-0.5 text-paper"
              aria-label="Remove photo"
            >
              <X size={10} />
            </button>
          </span>
        )}
        <input
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder={image ? 'What should I find to go with this?' : 'Ask the stylist: “a kurta for my cousin’s mehendi”'}
          className="h-10 min-w-0 flex-1 bg-transparent px-1 text-[15px] placeholder:text-muted/80 focus:outline-none"
          maxLength={300}
          disabled={busy}
          aria-label="Ask the stylist"
        />
        <button type="submit" className="btn-ink h-10 shrink-0 px-4" disabled={busy || (!text.trim() && !image)}>
          {busy ? <Loader2 size={16} className="animate-spin" /> : <ArrowRight size={16} />}
          <span className="hidden sm:inline">{busy ? 'Thinking' : 'Ask'}</span>
        </button>
      </form>
      {imgError && <p className="px-3 pb-1 pt-2 text-sm text-danger">{imgError}</p>}
      <div className="flex gap-2 overflow-x-auto px-1 pb-1 pt-2 [scrollbar-width:none]">
        {presets.map((p) => (
          <button key={p} type="button" className="chip shrink-0 py-1 text-xs" disabled={busy} onClick={() => submit(p)}>
            {p}
          </button>
        ))}
      </div>
    </div>
  );
}
