const KEY = 'dpr-shield-token';

export const token = {
  get: () => localStorage.getItem(KEY),
  set: (t: string) => localStorage.setItem(KEY, t),
  clear: () => localStorage.removeItem(KEY),
};

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function request(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  const t = token.get();
  if (t) headers.set('Authorization', `Bearer ${t}`);
  let res: Response;
  try {
    res = await fetch(`/api${path}`, { ...init, headers });
  } catch (e) {
    if ((e as Error).name === 'AbortError') throw e;
    throw new ApiError(0, 'The server cannot be reached. Check that the backend is running.');
  }
  if (!res.ok) {
    if (res.status === 401 && path !== '/login') {
      token.clear();
      window.dispatchEvent(new Event('signed-out'));
    }
    const body = await res.json().catch(() => null);
    const detail = body?.detail;
    throw new ApiError(res.status, typeof detail === 'string' ? detail : Array.isArray(detail) ? 'Check what you typed and try again.' : `The server answered with an error (${res.status}).`);
  }
  return res;
}

export const get = async <T,>(path: string, signal?: AbortSignal): Promise<T> => (await request(path, { signal })).json();
export const blob = async (path: string, signal?: AbortSignal) => (await request(path, { signal })).blob();
export const raw = (path: string, signal?: AbortSignal) => request(path, { signal });

export async function post<T>(path: string, body?: unknown): Promise<T> {
  const isForm = body instanceof FormData;
  const res = await request(path, {
    method: 'POST',
    body: body === undefined ? undefined : isForm ? body : JSON.stringify(body),
    headers: isForm || body === undefined ? {} : { 'Content-Type': 'application/json' },
  });
  return res.json();
}

export const remove = (path: string) => request(path, { method: 'DELETE' });

export async function save(path: string, name: string) {
  const url = URL.createObjectURL(await blob(path));
  const a = document.createElement('a');
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 5000);
}
