import { useEffect, useRef, useState } from 'react'
import { api } from '../api'
import type { Session, SizeAsk } from '../types'
import { Icon } from '../Icon'
import { lang, t as tr } from '../i18n'

// Who is waiting sets the speed limits (Sizing Guideline §2). Presets match server/sizing.py SPEED.
const WAIT = [
  { key: 'fast', name: 'Customer', icon: 'user', limit: 'TTFT ≤ 5 s', tip: 'TTFT ≤ 5 s · TPOT ≤ 30 ms' },
  { key: 'normal', name: 'Staff', icon: 'job', limit: 'TTFT ≤ 15 s', tip: 'TTFT ≤ 15 s · TPOT ≤ 60 ms' },
  { key: 'batch', name: 'Overnight', icon: 'moon', limit: 'no SLO', tip: 'no TTFT / TPOT SLO' },
  { key: 'custom', name: 'Custom', icon: 'sliders', limit: '', tip: '' },
] as const
const CARD = { A3: { name: 'Ascend 910C', gb: 128 }, A2: { name: 'Ascend 910B', gb: 64 } } as const

const DEFAULT: SizeAsk = { model: 'DeepSeek-V4-Flash', cases_day: 1000, peak_pct: 20, speed: 'normal', ttft_s: 10, tpot_ms: 50, npu: 'A3' }
const k = (n: number) => n >= 1024 ? `${(n / 1024).toFixed(n >= 10240 ? 0 : 1)}K` : String(n)
const num = (n: number) => n.toLocaleString('en')
const sec = (ms: number) => ms >= 10000 ? `${Math.round(ms / 1000)} s` : `${(ms / 1000).toFixed(1)} s`
const gb = (n: number) => n >= 10 ? `${num(Math.round(n))} GB` : `${n.toFixed(1)} GB`
const cards = (n: number) => tr(n === 1 ? '{n} card' : '{n} cards', { n })

function Num({ value, onChange, min, max, w, label }: { value: number; onChange: (n: number) => void; min: number; max: number; w: number; label: string }) {
  return <input className="inl" type="number" aria-label={label} style={{ width: w }} min={min} max={max} value={value}
    onChange={e => onChange(Math.min(max, Math.max(min, +e.target.value || min)))} />
}

export function SizeView({ s, onSession }: { s: Session; onSession: (s: Session) => void }) {
  const [ask, setAsk] = useState<SizeAsk>({ ...DEFAULT, ...Object.fromEntries(Object.entries(s.sizing?.ask ?? {}).filter(([, v]) => v != null)) })  // a stored null must not hide the default custom SLO
  const [models, setModels] = useState<string[]>([DEFAULT.model])
  const [work, setWork] = useState<string | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const first = useRef(true)

  const run = async (label: string, f: () => Promise<Session>) => {
    setWork(label); setErr(null)
    try { onSession(await f()) } catch (e) { setErr((e as Error).message) } finally { setWork(null) }
  }
  useEffect(() => { api.models().then(setModels).catch(() => {}) }, [])
  // first visit: measure the demo once; after that every edit re-sizes after a short pause
  useEffect(() => {
    if (!s.measure) { run(tr('Measuring the demo in Agent Studio…'), () => api.measure(s.id)); return }
    if (first.current && s.sizing?.answers) { first.current = false; return }
    first.current = false
    const t = setTimeout(() => run(tr('Working it out…'), () => api.size(s.id, ask)), 350)
    return () => clearTimeout(t)
  }, [ask, s.measure?.at]) // eslint-disable-line react-hooks/exhaustive-deps

  const m = s.measure, z = s.sizing?.answers ? s.sizing : null
  const answers = z?.answers ?? []
  const pick = ask.npu ?? 'A3'
  const a = answers.find(x => x.gen === pick) ?? answers[0]
  const set = (p: Partial<SizeAsk>) => setAsk(x => ({ ...x, ...p }))

  const mem = a?.memory?.min_npus ?? 0, thr = a?.tested.cards ?? 0
  // the answer is the largest of: fit the model, keep up at the busiest hour, whole 8-card servers
  const bars: [string, number][] = !a ? [] : [['VRAM', mem], [tr('Throughput'), thr],
    ...(a.cards > Math.max(mem, thr) ? [[tr('Full server'), a.cards] as [string, number]] : [])]
  const top = bars.findIndex(b => b[1] === a?.cards)
  const flows = (s.workflows ?? []).filter(w => w.ok)

  return (
    <article className="sheet size">
      <header className="sz-hero">
        <div>
          <p className="for">{tr('To run this demo on-prem at {c}', { c: s.customer })}</p>
          {a ? <>
            <h2 className="display"><span>{a.cards}</span> × {a.npu}</h2>
            <p className="sub">{tr(a.servers === 1 ? '{n} {s} server' : '{n} {s} servers', { n: a.servers, s: a.server })} · {a.fits
              ? tr('{p}% spare at the busiest hour', { p: Math.max(0, 100 - a.used_pct) })
              : <b className="bad">{tr('misses the TTFT / TPOT SLO (closest tested)')}</b>}</p>
          </> : <h2 className="display quiet">{work ?? tr('Working it out…')}</h2>}
        </div>
        <div className="seg" role="radiogroup" aria-label={tr('NPU card')}>
          {(['A3', 'A2'] as const).map(g => {
            const x = answers.find(o => o.gen === g)
            return <button key={g} role="radio" aria-checked={a?.gen === g} className={a?.gen === g ? 'on' : ''} disabled={!x} onClick={() => set({ npu: g })}>
              {CARD[g].name}<small>{x ? cards(x.cards) : tr('not tested')}</small></button>
          })}
        </div>
      </header>

      {err && <p className="size-err"><Icon name="alert" size={15} />{err}</p>}

      <section className="sz-ask">
        <label><Num label={tr('Cases per day')} value={ask.cases_day} min={1} max={10000000} w={96} onChange={n => set({ cases_day: n })} /> {tr('cases a day')}</label>
        <label><Num label={tr('Share in the busiest hour')} value={ask.peak_pct} min={1} max={100} w={58} onChange={n => set({ peak_pct: n })} />{tr('% in the busiest hour')}</label>
        <label><select className="inl" aria-label={tr('Model')} value={ask.model} onChange={e => set({ model: e.target.value })}>{models.map(x => <option key={x}>{x}</option>)}</select></label>
        <div className="seg3" role="radiogroup" aria-label={tr('Who waits for the answer')}>
          {WAIT.map(w => (
            <button key={w.key} role="radio" aria-checked={ask.speed === w.key} className={ask.speed === w.key ? 'on' : ''} onClick={() => set({ speed: w.key })}
              title={w.key === 'custom' ? tr('Set your own limits') : `${tr(w.name)}: ${tr(w.tip)}`}>
              <Icon name={w.icon} size={15} /><b>{tr(w.name)}</b><small>{w.key === 'custom' ? `TTFT ≤ ${ask.ttft_s ?? 10} s` : tr(w.limit)}</small>
            </button>
          ))}
        </div>
        {ask.speed === 'custom' && (
          <p className="custom">TTFT ≤ <Num label="TTFT SLO in seconds" value={ask.ttft_s ?? 10} min={0.1} max={600} w={64} onChange={n => set({ ttft_s: n })} /> s, TPOT ≤ <Num label="TPOT SLO in milliseconds" value={ask.tpot_ms ?? 50} min={1} max={1000} w={64} onChange={n => set({ tpot_ms: n })} /> ms</p>
        )}
      </section>

      {a && z && m ? (<>
        <ol className="sz-steps" aria-label={tr('How the answer is reached')}>
          <li>
            <span className="n">{tr('1 · From the demo')}</span>
            <b>{m.calls} <i>{tr('LLM calls / case')}</i></b>
            <small>{flows.length ? flows.map(w => s.plan?.ai?.find(x => x.key === w.key)?.name ?? w.name.split(' - ').pop()).join(' → ') : tr('{n} AI steps', { n: m.steps })} · {tr('measured in Agent Studio')}
              <button className="icon-btn" title={tr('Measure the demo again')} aria-label={tr('Measure the demo again')} disabled={!!work} onClick={() => run(tr('Measuring the demo in Agent Studio…'), () => api.measure(s.id))}>
                <Icon name={work === tr('Measuring the demo in Agent Studio…') ? 'spin' : 'refresh'} size={13} className={work === tr('Measuring the demo in Agent Studio…') ? 'rot' : ''} />
              </button></small>
          </li>
          <li>
            <span className="n">{tr('2 · Busiest hour')}</span>
            <b>{num(z.peak_calls_hour)} <i>{tr('LLM calls')}</i></b>
            <small>{num(ask.cases_day)} × {ask.peak_pct}% × {m.calls} · input ≤ {k(m.in_max)} · output ~{k(m.out_avg)} tokens</small>
          </li>
          <li className="out">
            <span className="n">{tr('3 · Cards')}</span>
            <div className="bars">
              {bars.map(([l, n], i) => (
                <p key={l} className={i === top ? 'hot' : ''}><span>{l}</span><span className="bar"><i style={{ width: `${Math.max(4, n / a.cards * 100)}%` }} /></span><b>{n}</b></p>
              ))}
            </div>
            <small>{tr(bars.length > 2 ? 'Cards come 8 to a server' : 'The larger need wins')}</small>
          </li>
        </ol>
        <dl className="sz-spec" aria-label={tr('Key figures')}>
          {a.memory && <div><dt>VRAM</dt><dd><b>{gb(a.memory.total_gb)}</b>
            <small>{tr('weights {w} · KV Cache {kv} · runtime {rt} GB', { w: num(Math.round(a.memory.weights_gb)), kv: a.memory.kv_gb < 10 ? a.memory.kv_gb.toFixed(1) : num(Math.round(a.memory.kv_gb)), rt: num(Math.round(a.memory.runtime_gb)) })}</small>
            <small>{tr('≥ {n} × {g} GB cards', { n: a.memory.min_npus, g: a.memory.npu_gb })} · {a.tested.row.format}</small></dd></div>}
          {a.memory && <div><dt>Concurrency</dt><dd><b>{a.memory.concurrency}</b>
            <small>{tr('+{h}% for bursts', { h: Math.round(z.headroom * 100) })}</small>
            <small>{tr('context {c} each', { c: k(a.memory.context) })}</small></dd></div>}
          <div><dt>TTFT</dt><dd><b className={z.ttft_ms && a.tested.row.ttft > z.ttft_ms ? 'bad' : ''}>{sec(a.tested.row.ttft)}</b>
            <small>{z.ttft_ms ? `SLO ≤ ${sec(z.ttft_ms)}` : tr('no SLO')} · {tr('Huawei test')}</small></dd></div>
          <div><dt>TPOT</dt><dd><b className={z.tpot_ms && a.tested.row.tpot > z.tpot_ms ? 'bad' : ''}>{Math.round(a.tested.row.tpot)} ms</b>
            <small>{z.tpot_ms ? `SLO ≤ ${z.tpot_ms} ms` : tr('no SLO')}</small></dd></div>
          <div><dt>QPS</dt><dd><b>{a.tested.adjusted_qps.toFixed(2)}</b>
            <small>{tr('per {n} cards', { n: a.tested.cards_per_setup })}</small>
            <small>{tr('need {q}', { q: z.need_qps.toFixed(3) })}</small></dd></div>
        </dl>
      </>) : m ? null : <p className="fine"><Icon name="spin" size={14} className="rot" />Measuring the demo in Agent Studio…</p>}

      {a && z && m && (
        <details className="dd how">
          <summary>{tr('How we worked this out')} <span>{tr('formulas and Huawei test results')}</span></summary>
          {lang === 'zh' ? <ol>
            <li><b>Load：</b>{num(ask.cases_day)} 件 × {ask.peak_pct}% × {m.calls} 次 LLM 调用 = 高峰小时 {num(z.peak_calls_hour)} 次（{z.need_qps.toFixed(3)} QPS）。每次 input {k(m.in_max)} / output {k(m.out_avg)} tokens。</li>
            {a.memory && <li><b>VRAM：</b>权重 {gb(a.memory.weights_gb)}（{a.tested.row.format}）+ KV Cache {gb(a.memory.kv_per_request_gb)}/请求 × Concurrency {a.memory.concurrency} + 10% runtime = {gb(a.memory.total_gb)} → {cards(a.memory.min_npus)}（{a.memory.npu_gb} GB/卡）。
              Concurrency = 每小时调用数 × 单次时长（TTFT + TPOT × output = {((a.tested.row.ttft + a.tested.row.tpot * m.out_avg) / 1000).toFixed(1)} s）÷ 3600，+{Math.round(z.headroom * 100)}% burst 余量。</li>}
            <li><b>Throughput：</b>{a.tested.server}，{a.tested.how}：input {k(a.tested.row.inp)} / output {k(a.tested.row.out)} 实测 {a.tested.row.qps.toFixed(3)} QPS，TTFT {sec(a.tested.row.ttft)}，TPOT {Math.round(a.tested.row.tpot)} ms
              <span className="src">{a.tested.row.source.sheet}，第 {a.tested.row.source.row} 行</span>。
              {a.tested.adjusted_qps !== a.tested.measured_qps && <>本演示输出更短，按比例折算为 {a.tested.adjusted_qps.toFixed(3)} QPS（最多 4 倍）。</>}
              {!a.tested.input_covered && <>输入长度超出所有实测（{k(a.tested.input_bucket)}），结果偏乐观。</>}
              {z.need_qps.toFixed(3)} ÷ {a.tested.adjusted_qps.toFixed(3)}，留 {Math.round(z.headroom * 100)}% 余量 → {a.tested.setups} × {a.tested.cards_per_setup} 张卡。</li>
            <li><b>结论：</b>取 VRAM 需求（{a.memory ? `${a.memory.min_npus} 张，按整机计 ${Math.ceil(a.memory.min_npus / 8) * 8} 张` : '无数据'}）与 Throughput 需求（{a.tested.cards} 张）中的较大值 = {a.cards} 张卡。</li>
          </ol> : <ol>
            <li><b>Load.</b> {num(ask.cases_day)} cases × {ask.peak_pct}% × {m.calls} LLM calls = {num(z.peak_calls_hour)} calls in the peak hour ({z.need_qps.toFixed(3)} QPS). Input {k(m.in_max)} / output {k(m.out_avg)} tokens per call.</li>
            {a.memory && <li><b>VRAM.</b> Weights {gb(a.memory.weights_gb)} ({a.tested.row.format}) + KV Cache {gb(a.memory.kv_per_request_gb)}/request × concurrency {a.memory.concurrency} + 10% runtime = {gb(a.memory.total_gb)} → {cards(a.memory.min_npus)} of {a.memory.npu_gb} GB.
              Concurrency = calls per hour × (TTFT + TPOT × output = {((a.tested.row.ttft + a.tested.row.tpot * m.out_avg) / 1000).toFixed(1)} s) ÷ 3,600, +{Math.round(z.headroom * 100)}% burst headroom.</li>}
            <li><b>Throughput.</b> {a.tested.server}, {a.tested.how}: {a.tested.row.qps.toFixed(3)} QPS at input {k(a.tested.row.inp)} / output {k(a.tested.row.out)}, TTFT {sec(a.tested.row.ttft)}, TPOT {Math.round(a.tested.row.tpot)} ms
              <span className="src">{a.tested.row.source.sheet}, row {a.tested.row.source.row}</span>.
              {a.tested.adjusted_qps !== a.tested.measured_qps && <> Scaled to {a.tested.adjusted_qps.toFixed(3)} QPS for this demo's shorter answers (max 4×).</>}
              {!a.tested.input_covered && <> Inputs longer than any test ({k(a.tested.input_bucket)}): optimistic.</>}
              {' '}{z.need_qps.toFixed(3)} ÷ {a.tested.adjusted_qps.toFixed(3)}, {Math.round(z.headroom * 100)}% spare → {a.tested.setups} × {a.tested.cards_per_setup} cards.</li>
            <li><b>Answer.</b> The larger of VRAM ({a.memory ? `${a.memory.min_npus}, in whole servers ${Math.ceil(a.memory.min_npus / 8) * 8}` : 'n/a'}) and throughput ({a.tested.cards}) = {a.cards} cards.</li>
          </ol>}
          <h4>{lang === 'zh' ? `${ask.model} 的全部实测配置` : `Every tested setup for ${ask.model}`}</h4>
          <ul className="setups">
            {z.setups!.map(o => <li key={o.setup} className={o.fits ? '' : 'miss'}><b>{cards(o.cards)}</b><span>{o.server}, {o.how}</span><span>TTFT {sec(o.row.ttft)} · TPOT {Math.round(o.row.tpot)} ms</span><span>{o.fits ? (lang === 'zh' ? `负载 ${o.used_pct}%` : `${o.used_pct}% busy`) : (lang === 'zh' ? '达不到要求' : 'misses limit')}</span></li>)}
          </ul>
          <p className="quiet small">{lang === 'zh' ? '基于华为 vLLM-Ascend 实测数据的规划估算，最终配置请以选定模型在目标硬件上的实测为准。' : "A planning figure from Huawei's vLLM-Ascend test results. Confirm with a test of the chosen model on the target hardware."}</p>
        </details>
      )}
      {work && a && <p className="fine"><Icon name="spin" size={14} className="rot" />{work}</p>}
    </article>
  )
}
