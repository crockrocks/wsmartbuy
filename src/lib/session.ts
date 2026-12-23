import { useSyncExternalStore } from 'react';

export interface Session {
  userId: string | null;
  email: string | null;
  profileComplete: boolean;
  /** The server stopped accepting the last session, so the user has to sign in again. */
  expired: boolean;
}

const EVENT = 'wsb-session';
let cached: Session | null = null;
let cachedKey = '';

function read(): Session {
  const storedId = localStorage.getItem('userId');
  // Sessions saved before tokens were kept can't be verified, so they count as signed out.
  const signedIn = !!storedId && !!getToken();
  const userId = signedIn ? storedId : null;
  const email = signedIn ? localStorage.getItem('userEmail') : null;
  const profileComplete = signedIn && localStorage.getItem('profileComplete') === 'true';
  const expired = !signedIn && (!!storedId || localStorage.getItem('sessionExpired') === 'true');
  const key = `${userId}|${email}|${profileComplete}|${expired}`;
  if (!cached || key !== cachedKey) {
    cached = { userId, email, profileComplete, expired };
    cachedKey = key;
  }
  return cached;
}

function emit() {
  window.dispatchEvent(new Event(EVENT));
}

function subscribe(cb: () => void) {
  window.addEventListener(EVENT, cb);
  window.addEventListener('storage', cb);
  return () => {
    window.removeEventListener(EVENT, cb);
    window.removeEventListener('storage', cb);
  };
}

export function useSession(): Session {
  return useSyncExternalStore(subscribe, read);
}

export function getSession(): Session {
  return read();
}

export function getToken(): string | null {
  return localStorage.getItem('token');
}

export function signIn(userId: string, token: string, email: string, profileComplete: boolean) {
  localStorage.removeItem('sessionExpired');
  localStorage.setItem('token', token);
  localStorage.setItem('isLoggedIn', 'true');
  localStorage.setItem('userId', userId);
  localStorage.setItem('userEmail', email);
  localStorage.setItem('profileComplete', String(profileComplete));
  emit();
}

export function markProfileComplete() {
  localStorage.setItem('profileComplete', 'true');
  emit();
}

export function signOut({ expired = false } = {}) {
  ['isLoggedIn', 'userId', 'userEmail', 'profileComplete', 'token', 'sessionExpired'].forEach((k) =>
    localStorage.removeItem(k),
  );
  if (expired) localStorage.setItem('sessionExpired', 'true');
  emit();
}
