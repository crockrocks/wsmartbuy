import { useState, type ReactNode } from 'react';
import { useNavigate } from 'react-router-dom';
import { Loader2 } from 'lucide-react';
import { api } from '../lib/api';
import { getSession, markProfileComplete } from '../lib/session';

type Prefs = Record<
  | 'firstName' | 'lastName' | 'gender' | 'age' | 'height' | 'weight' | 'stylePreference'
  | 'seasonalPreference' | 'colorPreference' | 'budgetRange' | 'occasionPreference',
  string
>;

const empty: Prefs = {
  firstName: '', lastName: '', gender: '', age: '', height: '', weight: '', stylePreference: '',
  seasonalPreference: '', colorPreference: '', budgetRange: '', occasionPreference: '',
};

const opts = {
  gender: [['male', 'Men’s'], ['female', 'Women’s'], ['non-binary', 'Both'], ['prefer-not-to-say', 'Skip']],
  stylePreference: [['casual', 'Casual'], ['formal', 'Formal'], ['streetwear', 'Streetwear'], ['business-casual', 'Business casual'], ['athletic', 'Athletic'], ['bohemian', 'Bohemian'], ['vintage', 'Vintage'], ['minimalist', 'Minimalist']],
  seasonalPreference: [['summer', 'Summer'], ['spring', 'Monsoon / spring'], ['fall', 'Autumn'], ['winter', 'Winter'], ['year-round', 'Year round']],
  colorPreference: [['neutrals', 'Neutrals'], ['earth-tones', 'Earth tones'], ['cool-colors', 'Cool colours'], ['warm-colors', 'Warm colours'], ['pastels', 'Pastels'], ['bold-colors', 'Bold'], ['monochrome', 'Monochrome']],
  budgetRange: [['budget', 'Under ₹2,000'], ['mid-range', 'Up to ₹5,000'], ['premium', 'Up to ₹15,000'], ['luxury', 'No limit']],
  occasionPreference: [['everyday', 'Everyday'], ['work', 'Work'], ['special-occasions', 'Occasions'], ['outdoor-activities', 'Outdoors'], ['workouts', 'Workouts'], ['loungewear', 'Lounge']],
} as const;

const steps: { title: string; required: (keyof Prefs)[] }[] = [
  { title: 'About you', required: ['firstName', 'gender'] },
  { title: 'Fit and style', required: ['stylePreference'] },
  { title: 'Taste', required: ['colorPreference', 'budgetRange', 'occasionPreference'] },
];

function Group({ label, children }: { label: string; children: ReactNode }) {
  return (
    <fieldset>
      <legend className="mb-2.5 text-sm">{label}</legend>
      <div className="flex flex-wrap gap-2">{children}</div>
    </fieldset>
  );
}

export default function ProfileSetupPage() {
  const navigate = useNavigate();
  const [step, setStep] = useState(0);
  const [prefs, setPrefs] = useState<Prefs>(empty);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const set = (k: keyof Prefs) => (v: string) => setPrefs((p) => ({ ...p, [k]: v }));
  const chips = (k: keyof typeof opts) =>
    opts[k].map(([value, label]) => (
      <button
        type="button"
        key={value}
        aria-pressed={prefs[k] === value}
        className={`chip ${prefs[k] === value ? 'chip-on' : ''}`}
        onClick={() => set(k)(value)}
      >
        {label}
      </button>
    ));
  const input = (k: keyof Prefs, label: string, props: React.InputHTMLAttributes<HTMLInputElement> = {}) => (
    <label className="block">
      <span className="mb-1.5 block text-sm">{label}</span>
      <input className="field" value={prefs[k]} onChange={(e) => set(k)(e.target.value)} {...props} />
    </label>
  );

  const next = async () => {
    const missing = steps[step].required.filter((k) => !prefs[k].trim());
    if (missing.length) return setError('Pick an option for each question marked with a dot.');
    setError('');
    if (step < steps.length - 1) return setStep(step + 1);

    const { userId } = getSession();
    if (!userId) return navigate('/login');
    setBusy(true);
    try {
      await api.savePreferences(userId, prefs);
      markProfileComplete();
      navigate('/shop', { replace: true });
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const dot = <span className="ml-1 text-accent">•</span>;

  return (
    <div className="wrap max-w-2xl py-14">
      <div className="flex items-center gap-3">
        {steps.map((s, i) => (
          <div key={s.title} className={`h-0.5 flex-1 ${i <= step ? 'bg-ink' : 'bg-line'}`} />
        ))}
      </div>
      <p className="label mt-6">
        Step {step + 1} of {steps.length}
      </p>
      <h1 className="mt-2 text-4xl tracking-tight">{steps[step].title}</h1>

      <div className="mt-8 space-y-7">
        {step === 0 && (
          <>
            <div className="grid gap-4 sm:grid-cols-2">
              {input('firstName', 'First name •', { autoComplete: 'given-name' })}
              {input('lastName', 'Last name', { autoComplete: 'family-name' })}
            </div>
            <Group label="Shop for">{chips('gender')}</Group>
            <div className="max-w-[10rem]">{input('age', 'Age', { type: 'number', min: 13, max: 100, inputMode: 'numeric' })}</div>
          </>
        )}
        {step === 1 && (
          <>
            <div className="grid max-w-sm gap-4 sm:grid-cols-2">
              {input('height', 'Height (cm)', { type: 'number', min: 100, max: 230, inputMode: 'numeric' })}
              {input('weight', 'Weight (kg)', { type: 'number', min: 30, max: 250, inputMode: 'numeric' })}
            </div>
            <Group label="Your usual style">{chips('stylePreference')}{dot}</Group>
          </>
        )}
        {step === 2 && (
          <>
            <Group label="Colours you reach for">{chips('colorPreference')}{dot}</Group>
            <Group label="Budget per piece">{chips('budgetRange')}{dot}</Group>
            <Group label="Mostly dressing for">{chips('occasionPreference')}{dot}</Group>
            <Group label="Season">{chips('seasonalPreference')}</Group>
          </>
        )}
      </div>

      {error && <p className="mt-6 text-sm text-danger">{error}</p>}

      <div className="mt-10 flex items-center gap-3 border-t border-line pt-6">
        {step > 0 && (
          <button className="btn-quiet" onClick={() => setStep(step - 1)}>
            Back
          </button>
        )}
        <button className="btn-ink ml-auto px-7 py-3" onClick={next} disabled={busy}>
          {busy && <Loader2 size={16} className="animate-spin" />}
          {step < steps.length - 1 ? 'Continue' : 'See my edit'}
        </button>
      </div>
    </div>
  );
}
