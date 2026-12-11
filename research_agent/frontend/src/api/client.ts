function normalizeApiBase(raw?: string): string {
  if (!raw) return '/api/v1';
  const trimmed = raw.replace(/\/+$/, '');
  return trimmed.endsWith('/api/v1') ? trimmed : `${trimmed}/api/v1`;
}

export const API_URL = normalizeApiBase(import.meta.env.VITE_API_BASE_URL);
export const SSE_URL = normalizeApiBase(
  import.meta.env.VITE_SSE_BASE_URL || import.meta.env.VITE_API_BASE_URL || import.meta.env.VITE_API_URL
);

export class ApiError extends Error {
  status: number;
  data: any;

  constructor(status: number, data: any) {
    super(`API Error: ${status}`);
    this.status = status;
    this.data = data;
  }
}

async function fetchWithConfig(endpoint: string, options: RequestInit = {}) {
  const token = localStorage.getItem('token');
  const headers = {
    'Content-Type': 'application/json',
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
    ...options.headers,
  };

  const response = await fetch(`${API_URL}${endpoint}`, {
    ...options,
    headers,
  });

  if (!response.ok) {
    if (response.status === 401) {
      // Auto-logout on 401
      localStorage.removeItem('token');
      window.location.href = '/login';
    }
    const errorData = await response.json().catch(() => ({}));
    throw new ApiError(response.status, errorData);
  }

  return response.json();
}

export const api = {
  get: (endpoint: string) => fetchWithConfig(endpoint),
  post: (endpoint: string, data: any) => fetchWithConfig(endpoint, { method: 'POST', body: JSON.stringify(data) }),
  put: (endpoint: string, data: any) => fetchWithConfig(endpoint, { method: 'PUT', body: JSON.stringify(data) }),
  delete: (endpoint: string) => fetchWithConfig(endpoint, { method: 'DELETE' }),
  postForm: async (endpoint: string, data: URLSearchParams) => {
    const token = localStorage.getItem('token');
    const headers = {
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    };
    const response = await fetch(`${API_URL}${endpoint}`, {
      method: 'POST',
      headers,
      body: data,
    });
    if (!response.ok) {
      if (response.status === 401) {
        localStorage.removeItem('token');
        window.location.href = '/login';
      }
      const errorData = await response.json().catch(() => ({}));
      throw new ApiError(response.status, errorData);
    }
    return response.json();
  }
};
