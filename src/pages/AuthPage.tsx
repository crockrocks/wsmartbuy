import { useState, type FormEvent } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Loader2 } from 'lucide-react';
import { api } from '../lib/api';
import { signIn, useSession } from '../lib/session';

export default function AuthPage({ mode }: { mode: 'login' | 'register' }) {
  const isLogin = mode === 'login';
  const navigate = useNavigate();
  const { expired } = useSession();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError('');
    if (!isLogin && password.length < 8) return setError('Use at least 8 characters for your password.');
    if (!isLogin && password !== confirm) return setError('The two passwords don’t match.');
    setBusy(true);
    try {
      if (isLogin) {
        const { user_id, token } = await api.login(email.trim(), password);
        const done = await api.hasPreferences(user_id, token);
        signIn(user_id, token, email.trim(), done);
        navigate(done ? '/shop' : '/profile-setup', { replace: true });
      } else {
        const { user_id, token } = await api.register(email.trim(), password);
        signIn(user_id, token, email.trim(), false);
        navigate('/profile-setup', { replace: true });
      }
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="wrap grid min-h-[calc(100vh-14rem)] place-items-center py-16">
      <div className="w-full max-w-sm animate-rise">
        <p className="label">{isLogin ? 'Welcome back' : 'Two minutes, then it’s yours'}</p>
        <h1 className="mt-3 text-4xl tracking-tight">{isLogin ? 'Sign in' : 'Create your profile'}</h1>
        {isLogin && expired && <p className="mt-3 text-sm text-muted">Your session ended. Sign in again.</p>}
        <form onSubmit={submit} className="mt-8 space-y-4" noValidate>
          <label className="block">
            <span className="mb-1.5 block text-sm">Email</span>
            <input className="field" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
          </label>
          <label className="block">
            <span className="mb-1.5 block text-sm">Password</span>
            <input
              className="field"
              type="password"
              autoComplete={isLogin ? 'current-password' : 'new-password'}
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </label>
          {!isLogin && (
            <label className="block">
              <span className="mb-1.5 block text-sm">Confirm password</span>
              <input className="field" type="password" autoComplete="new-password" required value={confirm} onChange={(e) => setConfirm(e.target.value)} />
            </label>
          )}
          {error && <p className="text-sm text-danger">{error}</p>}
          <button className="btn-ink w-full py-3" disabled={busy || !email || !password}>
            {busy && <Loader2 size={16} className="animate-spin" />}
            {isLogin ? 'Sign in' : 'Create account'}
          </button>
        </form>
        <p className="mt-6 text-sm text-muted">
          {isLogin ? 'New here? ' : 'Already have an account? '}
          <Link to={isLogin ? '/register' : '/login'} className="text-ink underline underline-offset-4">
            {isLogin ? 'Create a profile' : 'Sign in'}
          </Link>
          <span className="mx-2">·</span>
          <Link to="/shop" className="text-ink underline underline-offset-4">
            Browse without one
          </Link>
        </p>
      </div>
    </div>
  );
}
