import { useEffect, useRef, useState } from 'react'
import { lang, t } from './i18n'
import type { Msg, Session } from './types'
import { Icon } from './Icon'

// Renders pasted notes the way people write them: title line, who was there, bullets.
export function Notes({ text }: { text: string }) {
  const lines = text.trim().split('\n')
  const title = lines.shift() ?? ''
  const meta = lines[0] && lines[0].trim() && !/^[-*•]/.test(lines[0].trim()) ? lines.shift() : null
  const blocks: (string | string[])[] = []
  for (const raw of lines) {
    const t = raw.trim()
    if (!t) continue
    if (/^[-*•]\s*/.test(t)) {
      const last = blocks[blocks.length - 1]
      if (Array.isArray(last)) last.push(t.replace(/^[-*•]\s*/, ''))
      else blocks.push([t.replace(/^[-*•]\s*/, '')])
    } else blocks.push(t)
  }
  return (
    <div className="notes">
      <b className="notes-t">{title}</b>
      {meta && <span className="notes-m">{meta}</span>}
      {blocks.map((b, i) => Array.isArray(b)
        ? <ul key={i}>{b.map((x, j) => <li key={j}>{x}</li>)}</ul>
        : <p key={i}>{b}</p>)}
    </div>
  )
}

// Top-level on purpose: defined inside Chat it was a new component on every poll, so React remounted every
// message twice a second (the flicker while building; open "sources" folds snapped shut).
function Factory({ children }: { children: React.ReactNode }) {
  return <div className="m"><div className="who"><span className="bot"><Icon name="factory" size={13} /></span>{t('Demo Factory')}</div>{children}</div>
}

interface Props {
  s: Session
  onAnswer: (q: string, o: number) => void
  onSkip: () => void
  onSend: (t: string) => void
  onRetry: () => void
  onLogo: (f: File) => void
  askRef: React.RefObject<HTMLTextAreaElement | null>
  pending: boolean
}

export function Chat({ s, onAnswer, onSkip, onSend, onRetry, onLogo, askRef, pending }: Props) {
  const fileRef = useRef<HTMLInputElement>(null)
  const end = useRef<HTMLDivElement>(null)
  const [text, setText] = useState('')
  useEffect(() => { end.current?.parentElement?.scrollTo({ top: 1e6, behavior: 'smooth' }) }, [s.thread.length, s.status])

  const canType = (s.status === 'planned' || s.status === 'ready' || s.status === 'asking' || s.status === 'choosing') && !pending
  const lastResult = [...s.thread].reverse().find(m => m.kind === 'result')
  const lastError = [...s.thread].reverse().find(m => m.kind === 'error')
  const send = (t: string) => { if (t.trim() && canType) { onSend(t.trim()); setText('') } }
  const placeholder = s.status === 'planned' ? t('Change the story, e.g. make the hero a bigger loan')
    : t(s.status === 'ready' ? 'Ask for a change' : s.status === 'asking' ? 'Or type your own answer' : s.status === 'choosing' ? 'Or describe your own use case' : 'Working…')

  const render = (m: Msg) => {
    if (m.kind === 'logo') return (
      <div className="m you bare" key={m.id}><figure className="logo-msg"><img src={`/d/${s.id}/logo?v=${m.id}`} alt={t('Customer logo')} /><figcaption>{t('Customer logo')}</figcaption></figure></div>
    )
    if (m.role === 'user') return m.kind === 'notes'
      ? <div className="m" key={m.id}><div className="who">{t('You')}</div><Notes text={m.text!} /></div>
      : <div className="m you" key={m.id}><p>{m.text}</p></div>
    if (m.kind === 'steps') return (
      <div className="m" key={m.id}>
        <ol className="steps">
          {m.steps!.map(x => (
            <li key={x.label} className={x.state}>
              {x.state === 'done' ? <Icon name="check" size={13} /> : x.state === 'running' ? <Icon name="spin" size={13} className="rot" /> : <i />}
              {t(x.label)}
            </li>
          ))}
        </ol>
      </div>
    )
    if (m.kind === 'brief' && s.brief) return (
      <Factory key={m.id}>
        {lang === 'zh' ? <p><b>{s.customer}</b>：{s.brief.about}</p> : <p>This is <b>{s.customer}</b>: {s.brief.about.replace(/\.$/, '')}.</p>}
        {s.brief.sources.length > 0 && (
          <details className="cites">
            <summary>{t('{n} sources', { n: s.brief.sources.length })}</summary>
            <ul>{s.brief.sources.map(x => <li key={x.url}><a href={x.url} target="_blank" rel="noreferrer">{x.title}</a></li>)}</ul>
          </details>
        )}
      </Factory>
    )
    if (m.kind === 'question') {
      const q = s.questions.find(x => x.id === m.question)
      if (!q) return null
      return (
        <div className="m q" key={m.id}>
          <h3>{q.text}</h3>
          <div role="radiogroup" aria-label={q.text}>
            {q.options.map((o, i) => (
              <button key={i} role="radio" aria-checked={q.answer === i} disabled={q.answer !== null || pending}
                className={'opt' + (q.answer === i ? ' picked' : '')} onClick={() => onAnswer(q.id, i)}>
                <span className="dot" /><span><b>{o.label}</b><small>{o.hint}</small></span>
              </button>
            ))}
          </div>
          {q.answer === null && s.status === 'asking' && <button className="link" onClick={onSkip}>{t('Skip, use your best guess')}</button>}
        </div>
      )
    }
    if (m.kind === 'error') return (
      <Factory key={m.id}>
        <p className="bad">{m.text}</p>
        {m === lastError && s.status === 'stopped' && <button className="btn sm" onClick={onRetry} disabled={pending}>{t('Try again')}</button>}
      </Factory>
    )
    if (m.kind === 'result') return (
      <Factory key={m.id}>
        <p><b className="ver">{t('v{n} is ready.', { n: m.version! })}</b> {m.version === 1 ? m.text : <>{t('Changed: ')}{m.text}</>}</p>
        {m === lastResult && s.suggestions.length > 0 && s.status === 'ready' && (
          <div className="sugs">{s.suggestions.map(x => <button key={x} className="chip" disabled={pending} onClick={() => onSend(x)}>{x}</button>)}</div>
        )}
      </Factory>
    )
    return <Factory key={m.id}><p>{m.text}</p></Factory>
  }

  return (
    <section className="chat" aria-label={t('Conversation')}>
      <div className="thread" aria-live="polite">{s.thread.map(render)}<div ref={end} /></div>
      <form className="ask" onSubmit={e => { e.preventDefault(); send(text) }}>
        <label htmlFor="ask" className="sr">{t('Message')}</label>
        <textarea id="ask" ref={askRef} value={text} disabled={!canType} placeholder={placeholder} rows={2}
          onChange={e => setText(e.target.value)} onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send(text) } }} />
        <input ref={fileRef} type="file" accept="image/png,image/jpeg,image/webp,image/svg+xml" hidden
          onChange={e => { const f = e.target.files?.[0]; if (f) onLogo(f); e.target.value = '' }} />
        <button type="button" className="attach" onClick={() => fileRef.current?.click()} disabled={pending || s.status === 'building' || s.status === 'changing'}
          aria-label={t("Add the customer's logo")} title={t("Add the customer's logo")}><Icon name="clip" size={18} /></button>
        <button className="send" disabled={!canType || !text.trim()} aria-label={t('Send')}><Icon name="up" /></button>
      </form>
    </section>
  )
}
