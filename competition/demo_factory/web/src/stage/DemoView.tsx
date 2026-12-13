import { useLayoutEffect, useRef, useState } from 'react'
import { t as tr } from '../i18n'
import type { Session } from '../types'
import { Icon } from '../Icon'

const appUrl = (s: Session, n: number) => `/d/${s.id}/${n}`

// Apps are built for a desktop screen: shrink them to fit with `zoom`, not transform (clicks in a transformed iframe can miss).
const DESK = 1280  // the width the builder designs and checks the app at
function Scaled({ children }: { children: React.ReactNode }) {
  const box = useRef<HTMLDivElement>(null)
  const [k, setK] = useState(1)
  useLayoutEffect(() => {
    const el = box.current!
    const ro = new ResizeObserver(() => setK(Math.min(1, el.clientWidth / DESK)))
    ro.observe(el)
    return () => ro.disconnect()
  }, [])
  return (
    <div className="scaled" ref={box}>
      <div style={{ width: DESK, height: `calc(100% / ${k})`, zoom: k }}>{children}</div>
    </div>
  )
}

// The built app, framed like a browser. Generated code runs sandboxed: scripts yes, nothing else.
function Frame({ s, n }: { s: Session; n: number }) {
  return (
    <div className="browser">
      <div className="chrome">
        <span className="lights"><i /><i /><i /></span>
        <span className="url"><Icon name="lock" size={12} />{location.host}{appUrl(s, n)}</span>
        <span className="vtag">v{n}</span>
      </div>
      <Scaled><iframe title={`${s.title} v${n}`} src={appUrl(s, n)} sandbox="allow-scripts allow-forms allow-modals allow-popups allow-popups-to-escape-sandbox allow-downloads" /></Scaled>
    </div>
  )
}

export function DemoView({ s, onSize, onVideo }: { s: Session; onSize: () => void; onVideo: () => void }) {
  const latest = s.versions.length
  const [shown, setShown] = useState(latest)
  const [compare, setCompare] = useState(false)
  const [copied, setCopied] = useState(false)
  const n = Math.min(shown, latest) || latest
  const share = location.origin + appUrl(s, n)

  const copy = async () => {
    try { await navigator.clipboard.writeText(share) } catch { /* clipboard is blocked on plain http: Full screen still opens it */ }
    setCopied(true)
    setTimeout(() => setCopied(false), 1800)
  }

  return (
    <div className="demo">
      <div className="demo-bar">
        <div className="seg" role="tablist" aria-label={tr('Version')}>
          {s.versions.map(v => (
            <button key={v.n} role="tab" aria-selected={!compare && v.n === n} className={!compare && v.n === n ? 'on' : ''}
              onClick={() => { setShown(v.n); setCompare(false) }} title={v.note}>v{v.n}</button>
          ))}
          {latest > 1 && <button className={compare ? 'on' : ''} aria-pressed={compare} onClick={() => setCompare(c => !c)}><Icon name="columns" size={14} />{tr('Compare')}</button>}
        </div>
        <span className="grow" />
        <button className="btn sm" onClick={onSize} title={tr('What it takes to run this on-prem')}><Icon name="server" />{tr('On-prem')}</button>
        <button className="btn sm" onClick={onVideo}><Icon name="video" />{tr(s.video?.state === 'ready' ? 'Video' : 'Make video')}</button>
        <button className="btn sm ico" onClick={copy} title={tr(copied ? 'Link copied' : 'Copy share link')} aria-label={tr(copied ? 'Link copied' : 'Copy share link')}><Icon name={copied ? 'check' : 'share'} /></button>
        <a className="btn sm ico" href={share} target="_blank" rel="noreferrer" title={tr('Full screen')} aria-label={tr('Full screen')}><Icon name="expand" /></a>
      </div>
      {compare ? (
        <div className="compare">
          {s.versions.slice(-2).map(v => (
            <figure key={v.n}><figcaption><b>v{v.n}</b> {v.note}</figcaption><Frame s={s} n={v.n} /></figure>
          ))}
        </div>
      ) : <Frame s={s} n={n} />}
    </div>
  )
}
