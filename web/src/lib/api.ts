import type {
  AuditLog,
  LoginSession,
  Overview,
  Page,
  RecycleItem,
  Release,
  ReleaseSummary,
  Site,
  User,
} from './types'

export class ApiError extends Error {
  status: number
  code: string
  retryAfter?: number

  constructor(status: number, code: string, message: string, retryAfter?: number) {
    super(message)
    this.status = status
    this.code = code
    this.retryAfter = retryAfter
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    credentials: 'same-origin',
    ...init,
    headers: {
      ...(init?.body instanceof FormData ? {} : { 'Content-Type': 'application/json' }),
      ...init?.headers,
    },
  })
  if (!response.ok) {
    const payload = await response.json().catch(() => null)
    throw new ApiError(
      response.status,
      payload?.error?.code ?? 'request_failed',
      payload?.error?.message ?? '请求失败',
      Number(response.headers.get('retry-after')) || undefined,
    )
  }
  if (response.status === 204) return undefined as T
  return response.json() as Promise<T>
}

export const api = {
  overview: () => request<Overview>('/api/v1/overview'),
  setupStatus: () => request<{ required: boolean }>('/api/v1/setup/status'),
  setup: (body: { username: string; display_name: string; password: string }) =>
    request<User>('/api/v1/setup', { method: 'POST', body: JSON.stringify(body) }),
  login: (body: { username: string; password: string }) =>
    request<User>('/api/v1/auth/login', { method: 'POST', body: JSON.stringify(body) }),
  logout: () => request<void>('/api/v1/auth/logout', { method: 'POST' }),
  me: () => request<User>('/api/v1/auth/me'),
  sessions: () => request<LoginSession[]>('/api/v1/auth/sessions'),
  logoutAll: () => request<{ revoked: number }>('/api/v1/auth/sessions', { method: 'DELETE' }),
  sites: (query = '') => request<Page<Site>>(`/api/v1/sites${query}`),
  site: (slug: string) => request<Site>(`/api/v1/sites/${slug}`),
  createSite: (body: Partial<Site>) =>
    request<Site>('/api/v1/sites', { method: 'POST', body: JSON.stringify(body) }),
  updateSite: (slug: string, body: Partial<Site>) =>
    request<Site>(`/api/v1/sites/${slug}`, { method: 'PATCH', body: JSON.stringify(body) }),
  deleteSite: (slug: string) => request<void>(`/api/v1/sites/${slug}`, { method: 'DELETE' }),
  releases: (slug: string) => request<ReleaseSummary[]>(`/api/v1/sites/${slug}/releases`),
  releaseFiles: (id: number) =>
    request<{ release_id: number; checksum: string; files: Release['manifest_json'] }>(
      `/api/v1/releases/${id}/files`,
    ),
  activateRelease: (id: number) =>
    request<Release>(`/api/v1/releases/${id}/activate`, { method: 'POST' }),
  deleteRelease: (id: number) => request<void>(`/api/v1/releases/${id}`, { method: 'DELETE' }),
  recycle: () => request<RecycleItem[]>('/api/v1/recycle'),
  restoreRecycle: (id: number) =>
    request<Site>(`/api/v1/recycle/${id}/restore`, { method: 'POST' }),
  purgeRecycle: (id: number) => request<void>(`/api/v1/recycle/${id}`, { method: 'DELETE' }),
  users: () => request<User[]>('/api/v1/users'),
  createUser: (body: Record<string, unknown>) =>
    request<User>('/api/v1/users', { method: 'POST', body: JSON.stringify(body) }),
  updateUser: (id: number, body: Partial<User>) =>
    request<User>(`/api/v1/users/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
  deleteUser: (id: number) => request<void>(`/api/v1/users/${id}`, { method: 'DELETE' }),
  changePassword: (id: number, password: string) =>
    request<void>(`/api/v1/users/${id}/password`, {
      method: 'POST',
      body: JSON.stringify({ password }),
    }),
  audit: (query = '') => request<Page<AuditLog>>(`/api/v1/audit${query}`),
}

export function uploadRelease(
  slug: string,
  file: File,
  description: string,
  onProgress: (value: number) => void,
) {
  return new Promise<Release>((resolve, reject) => {
    const body = new FormData()
    body.append('file', file)
    body.append('description', description)
    const xhr = new XMLHttpRequest()
    xhr.open('POST', `/api/v1/sites/${slug}/releases`)
    xhr.withCredentials = true
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) onProgress(Math.round((event.loaded / event.total) * 100))
    }
    xhr.onerror = () => reject(new ApiError(0, 'network_error', '网络连接失败'))
    xhr.onload = () => {
      const payload = JSON.parse(xhr.responseText || '{}')
      if (xhr.status >= 200 && xhr.status < 300) resolve(payload as Release)
      else
        reject(
          new ApiError(
            xhr.status,
            payload?.error?.code ?? 'upload_failed',
            payload?.error?.message ?? '发布失败',
          ),
        )
    }
    xhr.send(body)
  })
}
