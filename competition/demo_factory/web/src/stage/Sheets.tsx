import { useEffect, useMemo, useState } from 'react'
import { lang, t, tl } from '../i18n'
import type { Plan, Scene, Session } from '../types'
import { Icon } from '../Icon'

// the story as the salesperson reads it: its Chinese copy over the English original (the builder keeps the English)
export function loc(p: Plan): Plan {
  const z = lang === 'zh' ? p.zh : null
  if (!z) return p
  return { ...p, title: z.title ?? p.title, for: z.for ?? p.for, pitch: z.pitch ?? p.pitch, data: z.data ?? p.data, language: z.language ?? p.language,
    not_included: z.not_included ?? p.not_included, story: p.story && { ...p.story, ...z.story },
    scenes: p.scenes?.map((sc, i) => ({ ...sc, title: z.scenes?.[i]?.title ?? sc.title, shows: z.scenes?.[i]?.shows ?? sc.shows })),
    docs: p.docs?.map((d, i) => ({ ...d, name: z.docs?.[i]?.name ?? d.name, shows: z.docs?.[i]?.shows ?? d.shows })) }
}

const host = (u: string) => u.replace(/^https?:\/\/(www\.)?/, '').split(/[/?#]/)[0]

function Sources({ list }: { list: { title: string; url: string }[] }) {
  if (!list.length) return null
  return (
    <details className="cites">
      <summary>{t('Sources ({n})', { n: list.length })}</summary>
      <ul>{list.map(x => <li key={x.url}><a href={x.url} target="_blank" rel="noreferrer">{x.title}</a><span>{host(x.url)}</span></li>)}</ul>
    </details>
  )
}

// Brief = "right customer, right problem?": who they are, the problem, the must-haves, and only what we assumed.
export function BriefSheet({ s }: { s: Session }) {
  const b = s.brief
  const guessed = s.points.filter(p => p.guessed && p.value)
  const open = s.points.filter(p => !p.value)
  return (
    <article className="sheet brief">
      <header className="sheet-hd">
        <div>
          <span className="tag">{t('Customer brief')}</span>
          <h2 className="display">{s.customer}</h2>
          {b ? <p className="sheet-sub">{b.about}{b.site && <> · <a href={b.site} target="_blank" rel="noreferrer">{host(b.site)}</a></>}</p>
            : <p className="sheet-sub">{t(s.status === 'stopped' ? 'Research did not finish.' : 'Looking them up…')}</p>}
        </div>
      </header>
      {b?.facts && b.facts.length > 0 && (
        <section className="note">
          <h3>{t('What we found')}</h3>
          <ul className="facts">{b.facts.map((f, i) => <li key={i}>{f.text}{f.url && <a className="cite" href={f.url} target="_blank" rel="noreferrer" title={f.title ?? ''}>{host(f.url)}</a>}</li>)}</ul>
        </section>
      )}
      {b && (
        <section className="note">
          <h3>{t('From the meeting')}</h3>
          <p>{b.today}{b.today && lang !== 'zh' && ' '}{b.want ? b.want : <span className="quiet">{t('No use case chosen yet.')}</span>}</p>
          {b.musts && b.musts.length > 0 && <p className="constraints"><span>{t('Constraints')}</span>{b.musts.join(' · ')}</p>}
        </section>
      )}
      {(guessed.length > 0 || (open.length > 0 && s.status === 'asking')) && (
        <section className="assumed">
          <h3>{t(guessed.length ? 'We assumed' : 'Still to confirm')}</h3>
          <dl>
            {guessed.map(p => <div key={p.key}><dt>{t(p.label)}</dt><dd>{p.value}</dd></div>)}
            {s.status === 'asking' && open.map(p => <div key={p.key} className="open"><dt>{t(p.label)}</dt><dd>{t('Asked in the chat')}</dd></div>)}
          </dl>
          {guessed.length > 0 && <p className="quiet small">{t('Wrong? Say so in the chat.')}</p>}
        </section>
      )}
      {b && <Sources list={b.sources} />}
    </article>
  )
}

// Ideas = when the notes name no use case: three options, each with what it is and why it fits, and (folded) the
// research behind them: what was searched, what was found, what was set aside.
export function IdeasSheet({ s, onPick, onOwn }: { s: Session; onPick: (i: number) => void; onOwn: () => void }) {
  const choosing = s.status === 'choosing'
  const r = s.research
  // the research as proof: each source with what was taken from it and which idea it backs; unused ones in one line
  const usedBy = (url: string) => s.ideas!.flatMap((x, i) => x.evidence.some(e => e.url === url) ? [i + 1] : [])
  const clean = (x: { title: string; url: string }) => { const t = x.title.replace(/^\[PDF\]\s*/i, '').trim(); return !t || /^https?:/.test(t) ? host(x.url) : t }
  const isPdf = (x: { title: string; url: string }) => /^\[PDF\]/i.test(x.title) || /\.pdf($|\?)/i.test(x.url)
  const cited = r ? r.sources.filter(x => r.findings.some(f => f.url === x.url) || usedBy(x.url).length) : []
  const rest = r ? r.sources.filter((x, i, a) => !cited.includes(x) && a.findIndex(y => host(y.url) === host(x.url)) === i) : []
  return (
    <article className="sheet ideas">
      <header className="sheet-hd">
        <div>
          <span className="tag">{s.customer}</span>
          <h2 className="display">{t('Suggested use cases')}</h2>
          <p className="sheet-sub">{t('Chosen from {n} candidates for how much work they take off people, how well an agent fits, and what their own sources show.', { n: s.ideas!.length + (r?.considered.length ?? 0) })}</p>
        </div>
      </header>
      {r && (
        <details className="dd">
          <summary>{t('How these were found')}<span>{t('{q} searches · {s} sources read · {o} options weighed', { q: r.queries.length, s: r.sources.length, o: s.ideas!.length + r.considered.length })}</span></summary>
          <div className="dd-body">
            <section><h4>{t('Evidence')}</h4>
              <ol className="src-list">{cited.map(x => {
                const backs = usedBy(x.url)
                return (
                  <li key={x.url}>
                    <div className="src-hd">
                      <a href={x.url} target="_blank" rel="noreferrer">{clean(x)}</a>
                      {isPdf(x) && <span className="src-tag">PDF</span>}
                      {clean(x) !== host(x.url) && <span className="src-host">{host(x.url)}</span>}
                      {backs.length > 0 && <span className="src-use">{t('Idea {n}', { n: backs.join(', ') })}</span>}
                    </div>
                    {r.findings.filter(f => f.url === x.url).map((f, j) => <p key={j}>{f.text}</p>)}
                  </li>)
              })}</ol>
              {rest.length > 0 && <p className="src-rest">{t('Also read, nothing used:')} {rest.map((x, i) =>
                <span key={x.url}>{i > 0 && ' · '}<a href={x.url} target="_blank" rel="noreferrer">{host(x.url)}</a></span>)}</p>}
            </section>
            {r.considered.length > 0 && <section><h4>{t('Ruled out')}</h4><dl className="out-list">{r.considered.map((c, i) =>
              <div key={i}><dt>{c.title}</dt><dd>{c.why_not}</dd></div>)}</dl></section>}
            <p className="dd-q">{t('Searched for')} {r.queries.map(q => q.startsWith(s.customer) ? q.slice(s.customer.length).trim() : q).join(' · ')}</p>
          </div>
        </details>
      )}
      <ol className="idea-list">
        {s.ideas!.map((x, i) => {
          const picked = s.idea === i
          return (
            <li key={i} className={(picked ? 'picked ' : '') + (!choosing && !picked ? 'dim' : '')}>
              <div className="idea-hd">
                <span className="idea-no">{i + 1}</span>
                <div><h3>{x.title}</h3><p className="idea-who">{x.who}</p></div>
                {picked ? <span className="idea-best on"><Icon name="check" size={13} />{t('Chosen')}</span> : i === 0 && <span className="idea-best">{t('Best fit')}</span>}
              </div>
              {x.problem
                ? <p className="idea-problem">{x.problem}<span className={'idea-seen' + (x.seen ? ' on' : '')}>{t(x.seen ? 'Seen in sources' : 'To confirm with them')}</span></p>
                : <p className="idea-why">{x.why}</p>}
              <p className="idea-what">{x.what ?? x.demo}</p>
              {x.evidence.slice(0, 1).map((e, j) => (
                <blockquote key={j}>“{e.quote}”<cite>{e.url ? <a href={e.url} target="_blank" rel="noreferrer">{clean({ title: e.title, url: e.url })}</a> : e.title}</cite></blockquote>
              ))}
              {choosing && <div className="idea-ft"><button className={'btn' + (i === 0 ? ' pri' : '')} onClick={() => onPick(i)}>{t('Use this')}<Icon name="arrow" /></button></div>}
            </li>
          )
        })}
      </ol>
      {choosing && <p className="idea-own">{t('Something else in mind?')} <button className="linkish" onClick={onOwn}>{t('Describe it in the chat')}</button></p>}
    </article>
  )
}

// Story = what the demo shows: a real situation, one hero record with hidden problems, the beats, its documents.
export function PlanSheet({ s, onBuild, onChange }: { s: Session; onBuild?: () => void; onChange?: () => void }) {
  const p = loc(s.plan!)
  const scenes: Scene[] = p.scenes ?? (p.flow ?? []).map(t => ({ title: t }))
  const row = (k: string) => p.rows?.find(r => r[0] === k)?.[1]
  const facts: [string, string | undefined][] = [[t('Sample data'), p.data ?? row('Sample data')], [t('Language'), p.language ?? row('Language')],
    [t('Not included'), p.not_included ?? row('Not included')]]
  const wfName = (key?: string | null) => key && p.ai?.find(a => a.key === key)?.name  // the plan's own short name; Studio names are cut at 64
  const test = s.story_test
  const plants = test?.plants.map((x, i) => ({ ...x, text: p.story?.plants?.[i] ?? x.text })) ?? (p.story?.plants ?? []).map(x => ({ text: x, found: undefined as boolean | undefined }))
  const built = s.docs ?? []
  return (
    <article className="sheet plan">
      <header className="sheet-hd">
        <div>
          <span className="tag">{t('Demo story')}</span>
          <h2 className="display">{p.title}</h2>
          <p className="sheet-for">{p.for}</p>
          {p.pitch && <p className="pitch">{p.pitch}</p>}
          <div className="sheet-acts">
            {s.status === 'planned' ? (
              <>
                <button className="btn pri" onClick={onBuild}>{t('Build this')}<Icon name="arrow" /></button>
                <button className="btn" onClick={onChange}>{t('Change something')}</button>
              </>
            ) : s.status === 'planning' ? <span className="quiet">{t('Updating the story…')}</span> : null}
          </div>
        </div>
      </header>

      {p.story && (
        <section className="tale">
          <p className="setting">{p.story.setting}</p>
          <div className="hero">
            <div className="hero-hd">
              <span><small>{t('The case the demo follows')}</small><b>{p.story.hero}</b></span>
              {test && <span className={'tested ' + (test.plants.every(x => x.found) ? 'ok' : 'warn')}>
                <Icon name={test.plants.every(x => x.found) ? 'check' : 'alert'} size={14} />
                {t('AI found {a} of {b}', { a: test.plants.filter(x => x.found).length, b: test.plants.length })}{test.fixed ? t(' after one fix') : ''}</span>}
            </div>
            <h4>{t('Hidden in its data')}</h4>
            <ul className="plants">
              {plants.map((x, i) => (
                <li key={i} className={x.found === undefined ? '' : x.found ? 'found' : 'missed'}>
                  {x.found === undefined ? <i /> : <Icon name={x.found ? 'check' : 'alert'} size={14} />}{x.text}
                </li>
              ))}
            </ul>
            {!test && <p className="quiet small">{t('Tested on Agent Studio when you build: the AI must find each one.')}</p>}
          </div>
        </section>
      )}

      <section className="story">
        <h3>{t('Scenes')}</h3>
        <ol>
          {scenes.map((sc, i) => (
            <li key={i} className={sc.lead ? 'lead' : ''}>
              <span className="no">{i + 1}</span>
              <div>
                <b>{sc.title}</b>
                {sc.shows && <p>{sc.shows}</p>}
                {sc.ai && <span className="ai-tag"><Icon name="flow" size={13} />{wfName(sc.ai) ?? t('AI step')} · Agent Studio</span>}
              </div>
            </li>
          ))}
        </ol>
        {p.story?.outcome && <p className="outcome"><Icon name="arrow" size={14} />{t('Ends with: ')}{p.story.outcome}</p>}
      </section>

      {(p.docs?.length ?? 0) > 0 && (
        <section className="story">
          <h3>{t('Sample documents')}</h3>
          <ul className="docs">
            {(built.length ? built : p.docs!).map(b0 => {
              const d = { ...b0, ...p.docs?.find(x => x.key === b0.key) }
              const ready = built.some(b => b.key === d.key)
              return (
                <li key={d.key}>
                  <span className="doc-ic"><Icon name="file" size={18} /></span>
                  <span className="doc-t"><b>{d.name}</b><small>{d.shows}</small></span>
                  {ready ? <span className="doc-a">
                    <a href={`/d/${s.id}/docs/${d.key}.html`} target="_blank" rel="noreferrer">{t('View')}</a>
                    {built.find(b => b.key === d.key)?.pdf && <a href={`/d/${s.id}/docs/${d.key}.pdf`} target="_blank" rel="noreferrer">PDF</a>}
                  </span> : <span className="quiet small">{t('Written at build')}</span>}
                </li>
              )
            })}
          </ul>
        </section>
      )}

      {s.workflows?.length ? (
        <section className="story">
          <h3>{t('Runs in Agent Studio')}</h3>
          <ul className="wfs">
            {s.workflows.map(w => (
              <li key={w.key}><Icon name="flow" size={15} /><span><b>{w.name}</b><small>{w.ok ? t('Live in {s}', { s: w.space }) : t('Test run failed')}</small></span></li>
            ))}
          </ul>
        </section>
      ) : null}
      <dl className="facts3">{facts.filter(f => f[1]).map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
    </article>
  )
}

const clock = (sec: number) => `${Math.floor(sec / 60)}:${String(Math.floor(sec % 60)).padStart(2, '0')}`
const TYPICAL: Record<string, string> = { 'Writing sample documents': 'usually 20-40 s', 'Setting up Agent Studio': 'usually 10-30 s', 'Writing the app': 'usually 1-2 min', 'Designing the look': 'usually 30-60 s', 'Building and testing': 'usually 4-8 min' }

// Real elapsed time per stage, from the server's start/end stamps; no guessed percentage.
export function BuildSheet({ s }: { s: Session }) {
  const stages = s.build?.stages ?? []
  const isChange = s.status === 'changing'
  const [, tick] = useState(0)
  const base = useMemo(() => ({ server: s.now ?? Date.now() / 1000, local: Date.now() / 1000 }), [s.now])
  useEffect(() => { const t = setInterval(() => tick(x => x + 1), 1000); return () => clearInterval(t) }, [])
  const serverNow = base.server + (Date.now() / 1000 - base.local)
  const total = stages[0]?.started ? serverNow - stages[0].started : 0
  return (
    <article className="sheet build">
      <header className="sheet-hd">
        <div>
          <span className="tag">{t(isChange ? 'Changing' : 'Building')}</span>
          <h2 className="display">{isChange ? t('Making v{n}', { n: s.versions.length + 1 }) : t('Building')}</h2>
          <p className="sheet-for">{t('{t} for {c}', { t: s.plan ? loc(s.plan).title : '', c: s.customer })} · {clock(Math.max(0, total))}</p>
        </div>
      </header>
      <ol className="stages">
        {stages.map(st => {
          const secs = st.started ? (st.ended ?? serverNow) - st.started : 0
          return (
            <li key={st.label} className={st.state}>
              <span className="sti">{st.state === 'done' ? <Icon name="check" size={16} /> : st.state === 'running' ? <Icon name="spin" size={16} className="rot" /> : null}</span>
              <div className="st-body">
                <b>{t(st.label)}</b>
                <span className="st-detail">{lang === 'zh' && st.label === 'Designing the look' ? t('Layout, brand, type and the key moment, for this customer') : tl(st.detail)}{st.state === 'running' && TYPICAL[st.label] && <> · {t(TYPICAL[st.label])}</>}</span>
                {st.label === 'Building and testing' && (s.build?.log?.length ?? 0) > 1 && (
                  <ol className="st-log">
                    {s.build!.log!.slice(-8).map((x, i) => <li key={i}><time>{clock(Math.max(0, x.at - st.started!))}</time>{tl(x.text)}</li>)}
                  </ol>
                )}
              </div>
              <span className="st-time">{st.state === 'waiting' ? '' : st.state === 'done' ? `${Math.max(1, Math.round(secs))}s` : clock(Math.max(0, secs))}</span>
            </li>
          )
        })}
      </ol>
    </article>
  )
}
