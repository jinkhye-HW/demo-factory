import { lang } from './i18n'
import type { Session, SizeAsk, Summary } from './types'

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch('/api' + path, { headers: { 'Content-Type': 'application/json' }, ...init })
  if (!r.ok) throw new Error((await r.json().catch(() => null))?.detail ?? `Request failed (${r.status})`)
  return r.json()
}
const post = <T,>(path: string, body?: unknown) => call<T>(path, { method: 'POST', body: body ? JSON.stringify(body) : undefined })

export const api = {
  list: () => call<Summary[]>('/sessions'),
  get: (id: string) => call<Session>(`/sessions/${id}`),
  create: (notes: string) => post<Session>('/sessions', { notes, lang }),
  answer: (id: string, question: string, option: number) => post<Session>(`/sessions/${id}/answer`, { question, option }),
  skip: (id: string) => post<Session>(`/sessions/${id}/skip`),
  idea: (id: string, index: number) => post<Session>(`/sessions/${id}/idea`, { index }),
  build: (id: string) => post<Session>(`/sessions/${id}/build`),
  message: (id: string, text: string) => post<Session>(`/sessions/${id}/message`, { text }),
  retry: (id: string) => post<Session>(`/sessions/${id}/retry`),
  measure: (id: string) => post<Session>(`/sessions/${id}/measure`),
  size: (id: string, ask: SizeAsk) => post<Session>(`/sessions/${id}/size`, ask),
  video: (id: string) => post<Session>(`/sessions/${id}/video`),
  models: () => call<string[]>('/sizing/models'),
  remove: (id: string) => call<{ ok: boolean }>(`/sessions/${id}`, { method: 'DELETE' }),
  logo: (id: string, file: File) => { const f = new FormData(); f.append('file', file); return call<Session>(`/sessions/${id}/logo`, { method: 'POST', body: f, headers: {} }) },
}

export const busy = (s: Session | Summary) => s.status === 'researching' || s.status === 'planning' || s.status === 'building' || s.status === 'changing' || ('video' in s && s.video?.state === 'recording')
