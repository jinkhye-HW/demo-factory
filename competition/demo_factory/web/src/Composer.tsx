import { useLayoutEffect, useRef, useState } from 'react'
import { t } from './i18n'
import { Icon } from './Icon'

export function Composer({ onStart, error }: { onStart: (notes: string) => Promise<void>; error: string | null }) {
  const [notes, setNotes] = useState('')
  const [busy, setBusy] = useState(false)
  const ta = useRef<HTMLTextAreaElement>(null)
  // grow with the text, like a chat box, up to a comfortable height
  useLayoutEffect(() => { const t = ta.current; if (t) { t.style.height = 'auto'; t.style.height = Math.min(t.scrollHeight, 340) + 'px' } }, [notes])
  const go = async () => { if (!notes.trim() || busy) return; setBusy(true); try { await onStart(notes) } finally { setBusy(false) } }
  return (
    <section className="composer">
      <div className="composer-in">
        <h1 className="display" dangerouslySetInnerHTML={{ __html: t('What do you want to <em>demo</em>?') }} />
        <form className="notes-sheet" onSubmit={e => { e.preventDefault(); go() }}>
          <label htmlFor="notes">{t('Tell us about the customer and what they need. Meeting notes work too, just paste them in.')}</label>
          <textarea id="notes" ref={ta} value={notes} rows={3} onChange={e => setNotes(e.target.value)} spellCheck={false}
            onKeyDown={e => { if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) { e.preventDefault(); go() } }}
            placeholder={t("e.g. CIMB's SME team wants loan officers to check application documents faster, in English and Bahasa")} />
          <div className="notes-foot">
            {error ? <span className="err" role="alert">{error}</span> : <span className="hint"><kbd>Ctrl</kbd> + <kbd>Enter</kbd> {t('to start')}</span>}
            <button className="btn pri" disabled={!notes.trim() || busy}>{busy ? t('Starting…') : t('Start')}<Icon name="arrow" /></button>
          </div>
        </form>
      </div>
    </section>
  )
}
