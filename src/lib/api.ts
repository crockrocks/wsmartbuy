import { getToken, signOut } from './session';

export interface Product {
  id: string;
  name: string;
  price: number;
  image: string;
  source: string;
  brand?: string;
  link: string;
  rating?: number;
  reviews?: number;
}

export type ClothType = 'upper' | 'lower' | 'overall';

export class ApiError extends Error {
  constructor(message: string, public status: number) {
    super(message);
  }
}

const BASE = `${import.meta.env.BASE_URL}api`;

function fallbackMessage(status: number) {
  if (status === 429) return 'Too many requests. Give it a minute and try again.';
  if (status === 503) return 'This demo has hit its limit for today. Try again tomorrow.';
  if (status >= 500) return 'The server had a problem. Try again in a moment.';
  return 'Something went wrong.';
}

async function request<T>(path: string, init?: RequestInit, token = getToken()): Promise<T> {
  const headers: Record<string, string> = {};
  if (init?.body) headers['Content-Type'] = 'application/json';
  if (token) headers.Authorization = `Bearer ${token}`;
  let res: Response;
  try {
    res = await fetch(`${BASE}${path}`, { ...init, headers });
  } catch {
    throw new ApiError("Couldn't reach the server. Is it running?", 0);
  }
  let data: Record<string, unknown> = {};
  try {
    data = await res.json();
  } catch {
    /* non-JSON error page */
  }
  // Only end the session that was actually refused: a newer sign-in may have replaced it meanwhile.
  if (res.status === 401 && token && token === getToken()) signOut({ expired: true });
  if (!res.ok || data.success === false) {
    const msg = typeof data.message === 'string' ? data.message : fallbackMessage(res.status);
    throw new ApiError(msg, res.status);
  }
  return data as T;
}

const post = <T>(path: string, body: unknown) =>
  request<T>(path, { method: 'POST', body: JSON.stringify(body) });

export const api = {
  login: (email: string, password: string) =>
    post<{ user_id: string; token: string }>('/login', { email, password }),

  register: (email: string, password: string) =>
    post<{ user_id: string; token: string }>('/register', { email, password }),

  // Takes the token as an argument because login calls this before the session is stored.
  hasPreferences: async (userId: string, token: string) => {
    try {
      await request(`/preferences/${encodeURIComponent(userId)}`, undefined, token);
      return true;
    } catch {
      return false;
    }
  },

  savePreferences: (userId: string, prefs: Record<string, string>) =>
    post('/preferences', { user_id: userId, ...prefs }),

  clothing: (q: { page: number; category: string; min: number; max: number; userId: string | null }) => {
    const p = new URLSearchParams({
      page: String(q.page),
      category: q.category,
      min_price: String(q.min),
      max_price: String(q.max),
    });
    if (q.userId) p.set('user_id', q.userId);
    return request<{ items: Product[]; has_more: boolean; query?: string }>(`/clothing?${p}`);
  },

  stylist: (message: string, image: string | null, userId: string | null) =>
    post<{ products: Product[]; styling_advice?: string; enhanced_query?: string }>('/chatbot', {
      message,
      image,
      user_id: userId,
    }),

  startTryOn: (body: {
    person_image: string;
    garment_image?: string;
    garment_url?: string;
    garment_desc: string;
    cloth_type: ClothType;
  }) =>
    post<{ job_id?: string; result_image?: string }>('/tryon', body),

  tryOnStatus: (jobId: string) =>
    request<{ status: string; result_image?: string }>(`/tryon/${encodeURIComponent(jobId)}`),
};

export const formatINR = (n: number) =>
  n > 0 ? `₹${n.toLocaleString('en-IN', { maximumFractionDigits: 0 })}` : 'See price';

/** Downscale an image file to a JPEG data URL so uploads stay small. */
export function fileToJpeg(file: File, maxSide = 1024, quality = 0.85): Promise<string> {
  return new Promise((resolve, reject) => {
    if (!file.type.startsWith('image/')) return reject(new Error('Please choose an image file.'));
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => {
      const scale = Math.min(1, maxSide / Math.max(img.width, img.height));
      const canvas = document.createElement('canvas');
      canvas.width = Math.round(img.width * scale);
      canvas.height = Math.round(img.height * scale);
      canvas.getContext('2d')!.drawImage(img, 0, 0, canvas.width, canvas.height);
      URL.revokeObjectURL(url);
      resolve(canvas.toDataURL('image/jpeg', quality));
    };
    img.onerror = () => {
      URL.revokeObjectURL(url);
      reject(new Error("That image couldn't be read."));
    };
    img.src = url;
  });
}

export const stripDataUrl = (d: string) => d.slice(d.indexOf(',') + 1);
