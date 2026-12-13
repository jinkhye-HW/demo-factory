import {
  ArrowRight, ArrowUp, Ban, Briefcase, Building2, Check, CirclePlay, ClipboardList, Clock, Columns2, Database, ExternalLink,
  Factory, FileCheck2, FileText, Globe, Inbox, Landmark, Languages, Lightbulb, Link, Quote, ListChecks, LoaderCircle, Lock, Maximize2,
  MessageCircleQuestion, Monitor, PanelLeftClose, PanelLeftOpen, NotebookPen, Server, Gauge, RefreshCw, Paperclip, Plus, Search, Sparkles, Trash2, TriangleAlert, UserRound, Workflow, Moon, SlidersHorizontal, Video, Download, Share2, type LucideIcon,
} from 'lucide-react'

const I: Record<string, LucideIcon> = {
  plus: Plus, trash: Trash2, clip: Paperclip, flow: Workflow, check: Check, arrow: ArrowRight, up: ArrowUp, link: Link, ext: ExternalLink, file: FileText, alert: TriangleAlert,
  lock: Lock, columns: Columns2, expand: Maximize2, factory: Factory, globe: Globe, search: Search, plan: ClipboardList,
  play: CirclePlay, idea: Lightbulb, quote: Quote, spark: Sparkles, notes: NotebookPen, bank: Landmark, ask: MessageCircleQuestion, railOpen: PanelLeftOpen, railClose: PanelLeftClose, spin: LoaderCircle, server: Server, gauge: Gauge, refresh: RefreshCw, moon: Moon, sliders: SlidersHorizontal, video: Video, download: Download, share: Share2,
  // the six points
  customer: Building2, user: UserRound, job: Briefcase, input: Inbox, output: FileCheck2, wow: Sparkles,
  // plan rows and build stages
  'Who uses it': UserRound, Today: Clock, 'With AI': Sparkles, Flow: Workflow, 'Sample data': Database, Language: Languages,
  'Not included': Ban, Screens: Monitor, Checks: ListChecks, 'Sample applications': Database, 'Test run': CirclePlay, Translate: Languages,
}

export function Icon({ name, size = 16, className }: { name: string; size?: number; className?: string }) {
  const C = I[name] ?? Sparkles
  return <C className={'ic ' + (className ?? '')} size={size} strokeWidth={1.9} aria-hidden="true" />
}
