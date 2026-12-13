/** Typed REST API client for FastAPI PostgreSQL backend. */

export async function apiRequest<T = any>(
  url: string,
  options: RequestInit = {}
): Promise<T> {
  const res = await fetch(url, {
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      ...(options.headers || {})
    },
    ...options
  });
  const text = await res.text();
  let data: any = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = { detail: text };
  }
  if (!res.ok) {
    throw new Error(data?.detail || `HTTP ${res.status}`);
  }
  return data as T;
}

export const apiGet = <T = any>(url: string) => apiRequest<T>(url, { method: 'GET' });
export const apiPost = <T = any>(url: string, body?: unknown) =>
  apiRequest<T>(url, { method: 'POST', body: body !== undefined ? JSON.stringify(body) : undefined });
export const apiPut = <T = any>(url: string, body?: unknown) =>
  apiRequest<T>(url, { method: 'PUT', body: body !== undefined ? JSON.stringify(body) : undefined });
export const apiPatch = <T = any>(url: string, body?: unknown) =>
  apiRequest<T>(url, { method: 'PATCH', body: body !== undefined ? JSON.stringify(body) : undefined });
export const apiDelete = <T = any>(url: string) => apiRequest<T>(url, { method: 'DELETE' });

export async function apiPostForm<T = any>(url: string, formData: FormData): Promise<T> {
  const res = await fetch(url, {
    method: 'POST',
    credentials: 'include',
    body: formData
  });
  const text = await res.text();
  let data: any = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = { detail: text };
  }
  if (!res.ok) {
    throw new Error(data?.detail || `HTTP ${res.status}`);
  }
  return data as T;
}
