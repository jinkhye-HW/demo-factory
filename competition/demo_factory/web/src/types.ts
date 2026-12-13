export type Status = 'researching' | 'choosing' | 'asking' | 'planning' | 'planned' | 'building' | 'changing' | 'ready' | 'stopped'

export interface Glance { label: string; value: string; url: string | null }
export interface Fact { text: string; url?: string | null; title?: string | null }
export interface Brief { facts?: Fact[]; about: string; site: string | null; want: string; today?: string; musts?: string[]; glance?: Glance[]; sources: { title: string; url: string }[] }
export interface Point { key: string; label: string; value: string | null; guessed: boolean }
export interface Option { label: string; hint: string; value: string }
export interface Question { id: string; point: string; text: string; options: Option[]; answer: number | null; custom: string | null }
export interface AiStep { key: string; name: string; what: string }
export interface Scene { title: string; shows?: string; ai?: string | null; lead?: boolean }
export interface Story { setting: string; hero: string; plants: string[]; outcome?: string }
export interface DocSpec { key: string; name: string; shows?: string }
export interface Plan { title: string; for: string; pitch?: string; story?: Story; docs?: DocSpec[]; scenes?: Scene[]; data?: string; language?: string; not_included?: string; rows?: [string, string][]; flow?: string[]; screens?: (string | { name?: string; line?: string })[]; ai?: AiStep[]; zh?: Partial<Plan> | null }
export interface Workflow { key: string; name: string; what: string; id: string; ok: boolean; secs: number; space: string }
export interface Stage { label: string; detail: string; state: 'waiting' | 'running' | 'done'; progress: number; started?: number; ended?: number }
export interface Version { n: number; note: string; at: number; kb: number }
export interface Step { label: string; state: 'waiting' | 'running' | 'done' }

export interface Msg {
  id: string
  role: 'user' | 'factory'
  kind: 'notes' | 'logo' | 'text' | 'steps' | 'brief' | 'question' | 'build' | 'result' | 'error'
  at: number
  text?: string
  question?: string
  version?: number
  steps?: Step[]
}

export interface Session {
  id: string
  customer: string
  title: string
  status: Status
  seed: number
  created: number
  updated: number
  notes: string
  retry: string | null
  brief: Brief | null
  points: Point[]
  questions: Question[]
  plan: Plan | null
  build: { stages: Stage[]; log?: { at: number; text: string }[] } | null
  versions: Version[]
  suggestions: string[]
  thread: Msg[]
  workflows?: Workflow[]
  logo?: string | null
  now?: number
  docs?: (DocSpec & { pdf: boolean })[]
  ideas?: Idea[]
  research?: { queries: string[]; sources: { title: string; url: string }[]; findings: Fact[]; considered: { title: string; why_not: string }[] }
  idea?: number | null
  measure?: Measure
  sizing?: Sizing
  video?: { state: 'recording' | 'ready' | 'failed'; n: number; at: number; error?: string; problems?: string[] }
  story_test?: { plants: { text: string; found: boolean }[]; fixed: boolean }
}

export interface Summary {
  id: string
  customer: string
  title: string
  status: Status
  seed: number
  created: number
  updated: number
  version: number
  agreed: number
  logo: boolean
  title_zh?: string | null
}

export type View = 'brief' | 'ideas' | 'plan' | 'demo' | 'size' | 'video'
export interface Idea { title: string; who: string; what?: string; why?: string; problem?: string; seen?: boolean; demo?: string; evidence: { quote: string; title: string; url: string | null }[] }

export interface Measure { steps: number; calls: number; in_avg: number; in_max: number; out_avg: number; tokens: number; how: string; at: number }
export interface BenchRow { model: string; setup: string; device: string; cards: number; format: string; layout: string; mode: string; inp: number; out: number; conc: number; ttft: number; tpot: number; qps: number; source: { file: string; sheet: string; row: number } }
export interface SizeOption { setup: string; server: string; how: string; servers: number; device: string; cards_per_setup: number; setups: number; cards: number; fits: boolean; row: BenchRow; measured_qps: number; adjusted_qps: number; input_bucket: number; input_covered: boolean; used_pct: number }
export interface SizeAsk { model: string; cases_day: number; peak_pct: number; speed: 'fast' | 'normal' | 'batch' | 'custom'; ttft_s?: number | null; tpot_ms?: number | null; npu?: 'A3' | 'A2' }
export interface Memory { weights_gb: number; kv_gb: number; kv_per_request_gb: number; runtime_gb: number; total_gb: number; context: number; concurrency: number; npu_gb: number; min_npus: number }
export interface SizeAnswer { gen: 'A3' | 'A2'; npu: string; server: string; cards: number; servers: number; fits: boolean; limit: 'memory' | 'speed'; memory: Memory | null; tested: SizeOption; used_pct: number }
export interface Sizing { ask: SizeAsk; peak_calls_hour: number; need_qps: number; ttft_ms: number | null; tpot_ms: number | null; headroom: number; answers?: SizeAnswer[]; setups?: SizeOption[] }
