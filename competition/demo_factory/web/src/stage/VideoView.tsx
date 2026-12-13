import { useState } from 'react'
import { api } from '../api'
import type { Session } from '../types'
import { Icon } from '../Icon'
import { t } from '../i18n'

// Optional last step: Chrome walks the tested story with captions, title and end card, saved as an MP4.
export function VideoView({ s, onSession }: { s: Session; onSession: (s: Session) => void }) {
  const [err, setErr] = useState<string | null>(null)
  const v = s.video, latest = s.versions.length
  const record = async () => { setErr(null); try { onSession(await api.video(s.id)) } catch (e) { setErr((e as Error).message) } }
  const secs = v?.state === 'recording' ? Math.max(0, Math.round((s.now ?? Date.now() / 1000) - v.at)) : 0
  const src = `/d/${s.id}/video.mp4?t=${v?.at}`

  return (
    <article className="sheet video">
      <header className="sheet-hd">
        <div>
          <h2>{t('Demo video')}</h2>
          <p className="sheet-sub">{t('v{n} · captioned walkthrough of the story', { n: v?.n ?? latest })}</p>
        </div>
        <div className="sheet-acts">
          {v?.state === 'ready' && <a className="btn sm" href={src} download><Icon name="download" />{t('Download MP4')}</a>}
          <button className={'btn sm' + (v?.state === 'ready' ? '' : ' pri')} disabled={v?.state === 'recording'} onClick={record}>
            <Icon name={v?.state === 'recording' ? 'spin' : 'video'} className={v?.state === 'recording' ? 'rot' : ''} />
            {v?.state === 'recording' ? t('Recording… {s} s', { s: secs }) : t(v ? 'Record again' : 'Record video')}
          </button>
        </div>
      </header>
      {err && <p className="size-err"><Icon name="alert" size={15} />{err}</p>}
      {v?.state === 'failed' && <p className="size-err"><Icon name="alert" size={15} />{t('Recording failed: ')}{v.error}</p>}
      {v?.state === 'ready' && v.n < latest && <p className="fine"><Icon name="alert" size={14} />{t('Made from v{a}. Record again for v{b}.', { a: v.n, b: latest })}</p>}
      <div className="player">
        {v?.state === 'ready' ? <video key={src} src={src} controls playsInline preload="metadata" />
          : <p><Icon name={v?.state === 'recording' ? 'spin' : 'video'} size={22} className={v?.state === 'recording' ? 'rot' : ''} />
            {t(v?.state === 'recording' ? 'Chrome is walking the story. Usually 1–3 minutes.' : 'Not recorded yet')}</p>}
      </div>
      {v?.state === 'ready' && !!v.problems?.length && <p className="fine">{t('Skipped in the walk: ')}{v.problems.join('; ')}</p>}
    </article>
  )
}
