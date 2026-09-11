export type User = {
  id: number
  username: string
  display_name: string
  role: 'admin' | 'editor'
  is_active: boolean
  created_at: string
  last_login_at: string | null
}

export type Site = {
  id: number
  slug: string
  name: string
  description: string
  entry_file: string
  not_found_mode: '404' | 'spa'
  is_active: boolean
  status: string
  active_release_id: number | null
  created_at: string
  updated_at: string
}

export type ReleaseSummary = {
  id: number
  site_id: number
  version: number
  rel_path: string
  file_count: number
  total_size: number
  checksum: string
  description: string
  created_by: number | null
  created_at: string
}

export type Release = ReleaseSummary & { manifest_json: ManifestFile[] }

export type Overview = {
  site_count: number
  active_site_count: number
  release_count: number
  total_size: number
  recent_release_dates: string[]
  recent_audit: AuditLog[]
}

export type ManifestFile = { path: string; size: number; sha256: string }

export type RecycleItem = {
  id: number
  kind: string
  slug: string
  size_bytes: number
  deleted_at: string
  purge_after: string
}

export type AuditLog = {
  id: number
  actor_name: string
  action: string
  resource_type: string
  resource_id: string | null
  result: string
  ip_address: string | null
  request_id: string | null
  details_json: Record<string, unknown>
  created_at: string
}

export type LoginSession = {
  id: number
  user_agent: string | null
  ip_address: string | null
  created_at: string
  last_seen_at: string
  expires_at: string
}

export type Page<T> = { items: T[]; total: number; page: number; page_size: number }
