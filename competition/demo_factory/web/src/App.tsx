import { useCallback, useEffect, useRef, useState } from 'react'
import { lang, setLang, t } from './i18n'
import { api, busy } from './api'
import type { Session, Summary, View } from './types'
import { Town } from './Town'
import { Icon } from './Icon'
import { Composer } from './Composer'
import { Chat } from './Chat'
import { BriefSheet, BuildSheet, IdeasSheet, PlanSheet } from './stage/Sheets'
import { DemoView } from './stage/DemoView'
import { SizeView } from './stage/SizeView'
import { VideoView } from './stage/VideoView'

type Route = { page: 'new' } | { page: 'session'; id: string }

function parse(): Route {
  const h = location.hash.replace(/^#/, '')
  const m = h.match(/^\/s\/(\w+)/)
  if (m) return { page: 'session', id: m[1] }
  return { page: 'new' }
}
function useRoute() {
  const [r, setR] = useState(parse)
  useEffect(() => { const f = () => setR(parse()); addEventListener('hashchange', f); return () => removeEventListener('hashchange', f) }, [])
  return r
}
const go = (h: string) => { location.hash = h }
// the demo's name in the UI language: the story's Chinese copy when there is one
const title = (x: { title: string; title_zh?: string | null; plan?: Session['plan'] }) => (lang === 'zh' && (x.title_zh ?? x.plan?.zh?.title)) || x.title

const ago = (at: number) => {
  const m = Math.round((Date.now() / 1000 - at) / 60)
  return m < 1 ? t('just now') : m < 60 ? t('{n} min ago', { n: m }) : m < 1440 ? t('{n} h ago', { n: Math.round(m / 60) }) : t('{n} d ago', { n: Math.round(m / 1440) })
}
// the steps: Ideas only appears when the notes had no use case and the factory proposed some; On-prem and Video are optional extras, opened from the demo bar
const stepsOf = (s: Session): View[] => s.ideas?.length ? ['brief', 'ideas', 'plan', 'demo'] : ['brief', 'plan', 'demo']
const reachedView = (s: Session): View =>
  s.versions.length || s.status === 'building' ? 'demo' : s.plan || s.status === 'planning' && s.questions.every(q => q.answer !== null) ? 'plan'
    : s.status === 'choosing' || s.idea != null ? 'ideas' : 'brief'
const reachedOf = (s: Session) => Math.max(stepsOf(s).indexOf(reachedView(s)), s.ideas?.length && s.idea != null ? 1 : 0)
const autoView = (s: Session): View => reachedView(s)

function useSession(id: string | null) {
  const [s, setS] = useState<Session | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const load = useCallback(async () => {
    if (!id) return
    try { setS(await api.get(id)); setErr(null) } catch (e) { setErr((e as Error).message) }
  }, [id])
  useEffect(() => { setS(null); load() }, [load])
  useEffect(() => {
    if (!s || !busy(s)) return
    const t = setTimeout(load, 450)
    return () => clearTimeout(t)
  }, [s, load])
  return { s, setS, err, load }
}

// Our mark: a factory silhouette with a red chimney puff, drawn to sit on the wordmark's baseline.
function FactoryMark() {
  return (
    <svg className="mark" width="26" height="22" viewBox="0 0 26 22" aria-hidden="true">
      <path d="M1 21V10l6 3.6V10l6 3.6V10l6 3.6V3.5h4V21z" fill="currentColor" />
      <circle cx="21" cy="1.6" r="1.5" fill="#CF3B4D" /><circle cx="24.3" cy="1" r=".9" fill="#E58A94" />
    </svg>
  )
}

// A customer tile: their initial on deep ink, the open session in Huawei red.
function Avatar({ x, size, on }: { x: Pick<Summary, 'id' | 'customer' | 'updated'> & { logo?: unknown }; size: number; on?: boolean }) {
  if (x.logo) return <span className={'av logo' + (on ? ' on' : '')} style={{ width: size, height: size }}><img src={`/d/${x.id}/logo?t=${x.updated}`} alt=""
    onLoad={e => { const i = e.currentTarget; if (i.naturalWidth > 1.6 * i.naturalHeight) i.classList.add('wide') }} /></span>
  return <span className={'av' + (on ? ' on' : '')} style={{ width: size, height: size, fontSize: size * 0.44 }}>{x.customer.trim()[0]?.toUpperCase()}</span>
}

export default function App() {
  const route = useRoute()
  return <Shell route={route} />
}

function Shell({ route }: { route: Route }) {
  const id = route.page === 'session' ? route.id : null
  const [list, setList] = useState<Summary[]>([])
  const { s, setS, err, load } = useSession(id)
  const [view, setView] = useState<View | null>(null)
  const [pending, setPending] = useState(false)
  const [startErr, setStartErr] = useState<string | null>(null)
  const askRef = useRef<HTMLTextAreaElement>(null)
  const [railOpen, setRailOpen] = useState(() => localStorage.getItem('df.rail') !== '0')
  const toggleRail = () => setRailOpen(o => { localStorage.setItem('df.rail', o ? '0' : '1'); return !o })

  const refreshList = useCallback(() => api.list().then(setList).catch(() => {}), [])
  const remove = async (x: Summary) => {
    if (!confirm(t('Delete "{c} - {t}"? Its versions and its Agent Studio workflows go too. This cannot be undone.', { c: x.customer, t: title(x) }))) return
    try { await api.remove(x.id) } catch (e) { alert((e as Error).message); return }
    if (x.id === id) go('/')
    refreshList()
  }
  useEffect(() => { refreshList() }, [refreshList, s?.status, s?.versions.length, s?.points.filter(p => p.value).length])
  useEffect(() => { setView(null) }, [s?.status, id])

  const act = async (f: () => Promise<Session>) => {
    setPending(true)
    try { setS(await f()) } catch { await load() } finally { setPending(false) }
  }
  const start = async (notes: string) => {
    setStartErr(null)
    try { const n = await api.create(notes); setS(n); go(`/s/${n.id}`) } catch (e) { setStartErr((e as Error).message) }
  }

  // the town sits under the demo list; once the list reaches it, the list wins and the town fades out
  const [full, setFull] = useState(false)
  useEffect(() => {
    const ul = document.querySelector('.rail ul'); if (!ul) return
    const f = () => setFull(ul.getBoundingClientRect().bottom > innerHeight - 330)
    const ro = new ResizeObserver(f); ro.observe(ul); addEventListener('resize', f); f()
    return () => { ro.disconnect(); removeEventListener('resize', f) }
  }, [route.page])

  const v: View | null = s ? view ?? autoView(s) : null
  const reached = s ? reachedOf(s) : -1
  const agreed = s ? s.points.filter(p => p.value).length : 0

  return (
    <div className={'app ' + (route.page === 'new' ? 'is-home' : 'is-session') + (railOpen ? '' : ' rail-shut') + (full ? ' rail-full' : '')}>
      <Town mode={route.page === 'new' ? 'home' : 'session'} busy={!!s && busy(s)} />
      <header className="top">
        <div className="brand">
          <button className="rail-tog" onClick={toggleRail} aria-label={railOpen ? t('Hide sidebar') : t('Show sidebar')} aria-expanded={railOpen}>
            <Icon name={railOpen ? 'railClose' : 'railOpen'} size={19} />
          </button>
          <a className="word" href="#/" aria-label="Demo Factory, new demo">
            <FactoryMark />
            <span className="w1">Demo</span><span className="w2">Factory</span>
          </a>
        </div>
        {s && <div className="crumb"><Avatar x={s} size={24} on /><b>{s.customer}</b>{s.title !== 'New demo' && <span>{title(s)}</span>}</div>}
        <div className="top-r">
          {s && (
            <nav className="track" aria-label="Progress">
              {stepsOf(s).map((n, i) => {
                const can = n === 'size' ? s.versions.length > 0 && s.status === 'ready' : i <= reached && !(n === 'demo' && s.versions.length === 0 && s.status !== 'building')
                return (
                  <div key={n} className="tn">
                    {i > 0 && <span className={'tl' + (i <= reached ? ' fill' : '')} />}
                    <button disabled={!can} aria-current={v === n || n === 'demo' && (v === 'size' || v === 'video') ? 'step' : undefined}
                      className={(i < reached ? 'done ' : i === reached ? 'now ' : '') + (v === n || n === 'demo' && (v === 'size' || v === 'video') ? 'view' : '')}
                      onClick={() => setView(n)}><Icon name={n === 'brief' ? 'search' : n === 'ideas' ? 'idea' : n === 'plan' ? 'plan' : n === 'size' ? 'server' : n === 'video' ? 'video' : 'play'} size={15} />{t(n === 'plan' ? 'Story' : n[0].toUpperCase() + n.slice(1))}</button>
                  </div>
                )
              })}
            </nav>
          )}
          <button className="lang" onClick={() => setLang(lang === 'zh' ? 'en' : 'zh')} title={lang === 'zh' ? 'Switch to English' : '切换到中文'}>{lang === 'zh' ? 'EN' : '中文'}</button>
          <span className="hw" role="img" aria-label="Huawei"><img src="/brand/huawei-flower.png" alt="" /><img src="/brand/huawei-word.png" alt="" /></span>
        </div>
      </header>

      <aside className="rail" aria-label={t('Your demos')}>
        <a className="btn pri block new" href="#/" title={t('New demo')} aria-current={route.page === 'new' ? 'page' : undefined}><Icon name="plus" /><span>{t('New demo')}</span></a>
        <h2>{t('Your demos')}</h2>
        {list.length === 0 && <p className="quiet small">{t('Nothing yet. Your demos will collect here.')}</p>}
        <ul>
          {list.map(x => (
            <li key={x.id}>
              <a href={`#/s/${x.id}`} title={x.customer} className={x.id === id ? 'on' : ''} aria-current={x.id === id ? 'page' : undefined}>
                <Avatar x={x} size={40} on={x.id === id} />
                <span className="rt">
                  <b>{x.customer}</b>
                  <span>{x.title === 'New demo' ? t(x.status === 'researching' ? 'Researching…' : x.status === 'stopped' ? 'Stopped' : 'Agreeing the demo') : title(x)}</span>
                  <small>{x.version ? `v${x.version} · ` : ''}{ago(x.updated)}</small>
                </span>
              </a>
              <button className="rail-del" disabled={busy(x)} title={busy(x) ? t("Can't delete while it is building") : t('Delete {c}', { c: x.customer })}
                aria-label={t('Delete {c}', { c: x.customer })} onClick={() => remove(x)}><Icon name="trash" size={15} /></button>
            </li>
          ))}
        </ul>
      </aside>

      <main className="main">
        {route.page === 'new' && <Composer onStart={start} error={startErr} />}
        {route.page === 'session' && err && <p className="play-msg">{err}</p>}
        {route.page === 'session' && s && (
          <div className={'session' + (v === 'size' || v === 'video' ? ' wide' : '')}>
            <Chat s={s} pending={pending} askRef={askRef}
              onAnswer={(q, o) => act(() => api.answer(s.id, q, o))}
              onSkip={() => act(() => api.skip(s.id))}
              onSend={t => act(() => api.message(s.id, t))}
              onRetry={() => act(() => api.retry(s.id))}
              onLogo={f => act(() => api.logo(s.id, f))} />
            <div className="stage" key={v}>
              {v === 'brief' && <BriefSheet s={s} />}
              {v === 'ideas' && s.ideas && <IdeasSheet s={s} onPick={i => act(() => api.idea(s.id, i))} onOwn={() => askRef.current?.focus()} />}
              {v === 'plan' && !s.plan && <div className="sheet wait"><Icon name="spin" size={18} className="rot" />{t('Writing the plan…')}</div>}
              {v === 'plan' && s.plan && <PlanSheet s={s} onBuild={() => act(() => api.build(s.id))} onChange={() => askRef.current?.focus()} />}
              {v === 'size' && <SizeView s={s} onSession={setS} />}
              {v === 'video' && <VideoView s={s} onSession={setS} />}
              {v === 'demo' && (s.status === 'building' || s.status === 'changing') && <BuildSheet s={s} />}
              {v === 'demo' && s.versions.length > 0 && s.status !== 'building' && s.status !== 'changing' && <DemoView key={s.versions.length} s={s} onSize={() => setView('size')} onVideo={() => setView('video')} />}
            </div>
          </div>
        )}
      </main>
      {agreed === 6 && <span className="sr" aria-live="polite">{t('All six points agreed')}</span>}
    </div>
  )
}
