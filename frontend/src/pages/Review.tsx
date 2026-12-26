import { FormEvent, lazy, Suspense, useCallback, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import { get, post, save } from '../api';
import { useUser } from '../App';
import { Cite, day, Meter, Show, Status } from '../components/Bits';
import PageViewer from '../components/PageViewer';
import type { Answer, Checked, DecisionCode, Doc, Evidence, Risk } from '../types';

const SiteMap = lazy(() => import('../components/SiteMap'));
const TABS = ['summary', 'contradictions', 'checklist', 'risk', 'schemes', 'site', 'ask'] as const;
type Tab = (typeof TABS)[number];
const tone = (score: number) => (score >= 55 ? 'bad' : score >= 25 ? 'warn' : 'good');
const AREAS: Record<string, string> = { cost: 'Cost', schedule: 'Schedule', environment: 'Environment and site', delivery: 'Delivery and upkeep' };

export default function Review() {
  const { id } = useParams();
  const { t } = useTranslation();
  const [params, setParams] = useSearchParams();
  const [doc, setDoc] = useState<Doc | null>(null);
  const [error, setError] = useState('');
  const [view, setView] = useState({ page: 1, quote: '' });
  const [open, setOpen] = useState(false);
  const tab = (TABS as readonly string[]).includes(params.get('tab') ?? '') ? (params.get('tab') as Tab) : 'summary';

  const load = useCallback(() => get<Doc>(`/documents/${id}`).then((d) => { setDoc(d); return d; }).catch((e) => { setError(e.message); return null; }), [id]);
  useEffect(() => {
    load().then((d) => {
      const first = d?.result?.consistency.find((c) => c.status === 'fail' && c.evidence.length)?.evidence[0];
      if (first) setView(first);
    });
  }, [load]);
  useEffect(() => {
    if (!doc || doc.status === 'done' || doc.status === 'failed') return;
    const timer = setTimeout(load, 1200);
    return () => clearTimeout(timer);
  }, [doc, load]);

  if (error) return <div className="page"><p role="alert" className="error">{error}</p><Link to="/">{t('register')}</Link></div>;
  if (!doc) return <p className="wait">Opening…</p>;
  if (doc.status !== 'done') return <div className="page"><h1>{doc.filename}</h1><p className={doc.status === 'failed' ? 'error' : 'working'}>{doc.error ?? `${doc.stage ?? 'Waiting'}…`}</p></div>;

  const show: Show = (e: Evidence) => { setView({ page: e.page, quote: e.quote }); setOpen(true); };
  const r = doc.result;
  const problems = r.consistency.filter((c) => c.status === 'fail').length;
  const counts: Partial<Record<Tab, number>> = { contradictions: problems, checklist: r.completeness.counts.missing + r.completeness.counts.partial };

  return (
    <div className={`file ${open ? 'show-page' : ''}`}>
      <div className="noting">
        <header className="file-head">
          <h1>{r.facts.title?.value ?? doc.filename}</h1>
          <p className="quiet">{doc.filename}, {r.pages} pages, read in {(doc.seconds ?? 0) < 1 ? 'under a second' : `${doc.seconds} seconds`}</p>
          <div className="actions">
            <button onClick={() => save(`/documents/${doc.id}/report.pdf`, `Review - ${doc.filename.replace(/\.\w+$/, '')}.pdf`)}>{t('report')}</button>
            <button onClick={() => save(`/documents/${doc.id}/findings.csv`, 'findings.csv')}>{t('csv')}</button>
          </div>
        </header>
        <div className="tabs" role="tablist" aria-label="Review">
          {TABS.map((x) => (
            <button key={x} role="tab" id={`tab-${x}`} aria-selected={tab === x} aria-controls="panel" onClick={() => setParams({ tab: x }, { replace: true })}>
              {t(x)}{counts[x] ? <b>{counts[x]}</b> : null}
            </button>
          ))}
        </div>
        <section id="panel" role="tabpanel" aria-labelledby={`tab-${tab}`} className="panel">
          {tab === 'summary' && <Summary doc={doc} show={show} reload={load} go={(x) => setParams({ tab: x }, { replace: true })} />}
          {tab === 'contradictions' && <Contradictions doc={doc} show={show} />}
          {tab === 'checklist' && <Checklist doc={doc} show={show} />}
          {tab === 'risk' && <RiskTab doc={doc} show={show} />}
          {tab === 'schemes' && <SchemesTab doc={doc} />}
          {tab === 'site' && <Site doc={doc} show={show} />}
          {tab === 'ask' && <Ask doc={doc} show={show} reload={load} />}
        </section>
      </div>
      <PageViewer id={doc.id} total={r.pages} page={view.page} quote={view.quote} onPage={(page) => setView({ page, quote: '' })} onClose={() => setOpen(false)} />
    </div>
  );
}

type P = { doc: Doc; show: Show };

function Summary({ doc, show, reload, go }: P & { reload: () => void; go: (t: Tab) => void }) {
  const { t } = useTranslation();
  const { facts: f, outcome: o, skipped_pages, ocr_pages } = doc.result;
  const c = doc.commentary;
  const place = [f.location.place, f.location.state].filter(Boolean).join(', ');
  const rows: [string, string | undefined, Evidence | null | undefined][] = [
    [t('cost'), f.total_cost?.display, f.total_cost?.evidence], [t('duration'), f.duration?.display, f.duration?.evidence], [t('location'), place || undefined, f.location.evidence],
    [t('agency'), f.agency?.value, f.agency?.evidence], [t('beneficiaries'), f.beneficiaries?.value, f.beneficiaries?.evidence],
  ];
  if (f.unit_cost) rows.push(['Unit cost', `₹${f.unit_cost.value} crore per km`, f.length_km?.evidence]);
  return (
    <>
      <div className={`outcome ${o.code}`}>
        <p>{t('suggestion')}</p>
        <h2>{t(o.code)}</h2>
        <ul>{o.reasons.map((x) => <li key={x}>{x}</li>)}</ul>
        {o.more > 0 && <button className="link" onClick={() => go('checklist')}>{o.more} more</button>}
      </div>
      {skipped_pages.length > 0 && <p className="error">Pages {skipped_pages.join(', ')} are scans that could not be read. Findings may be incomplete.</p>}
      {ocr_pages.length > 0 && <p className="info">Pages {ocr_pages.join(', ')} are scans read by OCR. Check their figures against the page.</p>}

      <h2>{t('facts')}</h2>
      <dl className="facts">{rows.map(([k, v, e]) => <div key={k}><dt>{k}</dt><dd>{v ?? <span className="quiet">{t('notFound')}</span>} <Cite evidence={e} show={show} /></dd></div>)}</dl>

      <h2>{t('summary')}</h2>
      {c.error && <p className="info">{c.error} The summary below quotes the document instead.</p>}
      <Claims checked={c.summary} show={show} />
      {c.notes.map((n) => <div key={n.id}><h3>{n.name}</h3>{n.claims.length ? <Claims checked={n} show={show} /> : <p className="quiet">Nothing found on this.</p>}</div>)}
      <p className="quiet">{c.mode === 'ai' ? `Written by ${c.model} and checked line by line. Struck-out lines failed the check.` : 'Quoted directly from the document.'}</p>

      <Decide doc={doc} reload={reload} />
    </>
  );
}

function Claims({ checked, show }: { checked: Checked; show: Show }) {
  if (!checked.claims.length) return <p className="quiet">No summary could be made.</p>;
  return (
    <ul className="claims">
      {checked.claims.map((c, i) => (
        <li key={i} className={c.verdict}>
          {c.verdict === 'supported' ? <span>{c.claim}</span> : <span><s>{c.claim}</s> <em>{c.reason}</em></span>} <Cite evidence={c.evidence} show={show} />
        </li>
      ))}
    </ul>
  );
}

function Decide({ doc, reload }: { doc: Doc; reload: () => void }) {
  const { t } = useTranslation();
  const user = useUser();
  const [decision, setDecision] = useState<DecisionCode | ''>('');
  const [note, setNote] = useState('');
  const [error, setError] = useState('');
  async function submit(e: FormEvent) {
    e.preventDefault();
    setError('');
    try {
      await post(`/documents/${doc.id}/decisions`, { decision, note });
      setDecision('');
      setNote('');
      reload();
    } catch (err) { setError((err as Error).message); }
  }
  return (
    <section className="decide">
      <h2>{t('yourDecision')}</h2>
      {user.role === 'viewer' ? <p className="quiet">Your account can read reviews but cannot record decisions.</p> : (
        <form onSubmit={submit}>
          <fieldset><legend className="sr">{t('decision')}</legend>
            {(['forward', 'clarify', 'return'] as const).map((d) => <label key={d} className="choice"><input type="radio" name="decision" required checked={decision === d} onChange={() => setDecision(d)} />{t(d)}</label>)}
          </fieldset>
          <label>{t('note')}<textarea required minLength={3} rows={3} value={note} onChange={(e) => setNote(e.target.value)} /></label>
          {error && <p role="alert" className="error">{error}</p>}
          <button className="primary">{t('record')}</button>
        </form>
      )}
      {doc.decisions.map((d) => <p key={d.id} className="past"><strong>{t(d.decision)}</strong> {d.note}<small>{d.decided_by}, {day(d.created_at)}</small></p>)}
    </section>
  );
}

function Contradictions({ doc, show }: P) {
  const order = { fail: 0, pass: 1, not_checked: 2 };
  const table = doc.result.cost_table;
  return (
    <>
      <ul className="rows">
        {[...doc.result.consistency].sort((a, b) => order[a.status] - order[b.status]).map((c) => (
          <li key={c.id}><Status value={c.status} /><div><h3>{c.title}</h3><p>{c.detail}</p>{c.evidence.map((e, i) => <Cite key={i} evidence={e} show={show} />)}</div></li>
        ))}
      </ul>
      {table && (
        <>
          <h2>Cost table on page {table.page}</h2>
          <table className="cost">
            <thead><tr><th>Item</th><th>Share</th><th className="num">{table.unit ? `₹ ${table.unit}` : 'Amount'}</th></tr></thead>
            <tbody>{table.items.map((i, n) => <tr key={n}><td>{i.label}</td><td><Meter value={(100 * i.value) / Math.max(table.sum, 0.01)} tone="good" label={`${((100 * i.value) / Math.max(table.sum, 0.01)).toFixed(1)}%`} /></td><td className="num">{i.value.toLocaleString('en-IN')}</td></tr>)}</tbody>
            <tfoot>
              <tr><td colSpan={2}>Sum of the rows</td><td className="num">{table.sum.toLocaleString('en-IN')}</td></tr>
              <tr className={table.ok ? '' : 'wrong'}><td colSpan={2}>Printed total</td><td className="num">{table.printed.toLocaleString('en-IN')}</td></tr>
            </tfoot>
          </table>
        </>
      )}
    </>
  );
}

function Checklist({ doc, show }: P) {
  const { t } = useTranslation();
  const [filter, setFilter] = useState('all');
  const { score, counts, items } = doc.result.completeness;
  return (
    <>
      <p className="lead">{score}% of the checklist is met, counting partly met items as half and weighting the important ones more.</p>
      <div className="filter" role="group" aria-label="Filter">
        {(['all', 'missing', 'partial', 'met'] as const).map((f) => <button key={f} aria-pressed={filter === f} onClick={() => setFilter(f)}>{t(f)} {f === 'all' ? items.length : counts[f]}</button>)}
      </div>
      <ul className="rows">
        {items.filter((i) => filter === 'all' || i.status === filter).map((i) => (
          <li key={i.id}><Status value={i.status} /><div><h3>{i.title}</h3><p>{i.status === 'met' ? <q>{i.evidence?.quote}</q> : <>{i.note} {i.ask}</>}</p><small>{i.clause}</small> <Cite evidence={i.evidence} show={show} /></div></li>
        ))}
      </ul>
    </>
  );
}

function RiskTab({ doc, show }: P) {
  const { t } = useTranslation();
  const [changes, setChanges] = useState<string[]>([]);
  const [now, setNow] = useState<Risk>(doc.result.risk);
  const [error, setError] = useState('');
  const before = doc.result.risk;
  useEffect(() => {
    if (!changes.length) { setNow(before); return; }
    let live = true;
    post<Risk>(`/documents/${doc.id}/what-if`, { changes }).then((x) => live && setNow(x)).catch((e) => live && setError(e.message));
    return () => { live = false; };
  }, [changes, before, doc.id]);
  return (
    <>
      <p className="score"><strong>{now.score}</strong> of 100 <Status value={now.level} /> {changes.length > 0 && <span>was {before.score}</span>}</p>
      <p className="quiet">Points come from fixed rules written for this prototype. They are not a trained model and not a probability.</p>
      {before.levers.length > 0 && (
        <fieldset className="levers"><legend>{t('whatIf')}</legend>
          {before.levers.map((l) => (
            <label key={l.id} className="choice"><input type="checkbox" checked={changes.includes(l.id)} onChange={(e) => setChanges(e.target.checked ? [...changes, l.id] : changes.filter((x) => x !== l.id))} /><span>{l.label}<small>{l.help}</small></span></label>
          ))}
        </fieldset>
      )}
      {error && <p role="alert" className="error">{error}</p>}
      {now.categories.map((c) => (
        <section key={c.id} className="area">
          <h2>{AREAS[c.id]} <Meter value={c.score} tone={tone(c.score)} label={`${c.score} of 100`} /> <span>{c.score}</span></h2>
          {c.factors.length === 0 && <p className="quiet">No rule was triggered.</p>}
          <ul>{c.factors.map((f) => <li key={f.title}><b>+{f.points}</b><div>{f.title}. <span className="quiet">{f.fix}</span> <Cite evidence={f.evidence} show={show} /></div></li>)}</ul>
        </section>
      ))}
    </>
  );
}

function SchemesTab({ doc }: { doc: Doc }) {
  return (
    <ul className="rows">
      {doc.result.schemes.map((s) => (
        <li key={s.id}><Status value={s.fit} /><div>
          <h3>{s.name}</h3><p>{s.summary}</p>
          <ul className="tests">{s.tests.map((x) => <li key={x.name}><strong>{x.name}:</strong> {x.detail}.</li>)}</ul>
          <p className="quiet">{s.caveat}</p>
        </div></li>
      ))}
    </ul>
  );
}

function Site({ doc, show }: P) {
  const l = doc.result.facts.location;
  if (!l.point) return <p>The document gives no coordinates and names no place in the offline list, so there is nothing to map.</p>;
  return (
    <>
      {l.mismatch ? <p className="error">The document says {l.mismatch.stated}, but its coordinates are in or next to {l.mismatch.found}.</p>
        : l.precision === 'coordinates' ? <p className="lead">The coordinates match the stated state. The nearest listed place is {l.nearest_place?.name}, {l.nearest_place?.km} km away.</p>
        : <p className="info">The document gives no coordinates. The marker shows the centre of {l.place}, not the site.</p>}
      {l.coordinates.map((c) => <p key={c.lat + c.lon}>{c.lat}, {c.lon} <Cite evidence={c.evidence} show={show} /></p>)}
      <Suspense fallback={<p className="wait">Opening the map…</p>}><SiteMap location={l} /></Suspense>
      <h2>National parks within 60 km</h2>
      {l.parks.length === 0 ? <p>None found.</p> : <table><thead><tr><th>Park</th><th>State</th><th className="num">Distance to edge</th></tr></thead><tbody>{l.parks.map((p) => <tr key={p.name} className={p.edge_km <= 10 ? 'wrong' : ''}><td>{p.name}</td><td>{p.state}</td><td className="num">about {p.edge_km} km</td></tr>)}</tbody></table>}
      <p className="quiet">Parks are drawn as circles of the right area, not as their legal boundary. Wildlife sanctuaries are not included. Use this to decide what to check, not to clear a site.</p>
    </>
  );
}

const IDEAS = ['Who benefits from this project?', 'Is the land available?', 'What clearances are pending?', 'Who will maintain it after completion?'];

function Ask({ doc, show, reload }: P & { reload: () => Promise<unknown> }) {
  const { t } = useTranslation();
  const [question, setQuestion] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  async function send(q: string) {
    setBusy(true);
    setError('');
    try {
      await post(`/documents/${doc.id}/questions`, { question: q });
      setQuestion('');
      await reload();
    } catch (e) { setError((e as Error).message); }
    setBusy(false);
  }
  return (
    <>
      <form className="ask" onSubmit={(e) => { e.preventDefault(); send(question); }}>
        <label htmlFor="q">{t('question')}</label>
        <div><input id="q" value={question} minLength={3} maxLength={500} required onChange={(e) => setQuestion(e.target.value)} /><button className="primary" disabled={busy}>{busy ? 'Reading…' : t('askButton')}</button></div>
      </form>
      {error && <p role="alert" className="error">{error}</p>}
      {doc.questions.length === 0 && <div className="ideas">{IDEAS.map((q) => <button key={q} disabled={busy} onClick={() => send(q)}>{q}</button>)}</div>}
      <div aria-live="polite">{[...doc.questions].reverse().map((q) => <article key={q.id} className="qa"><h3>{q.question}</h3><Reply a={q.answer} show={show} /></article>)}</div>
    </>
  );
}

function Reply({ a, show }: { a: Answer; show: Show }) {
  if (a.mode === 'none') return <p>{a.text}</p>;
  return (
    <>
      {a.error && <p className="info">{a.error} These lines are quoted from the document instead.</p>}
      <Claims checked={a} show={show} />
      {a.mode === 'ai' && <p className="quiet">{a.flagged ? `The AI wrote ${a.claims.length} statements. ${a.flagged} failed the check and should not be used.` : 'Every statement was found in the document.'}</p>}
    </>
  );
}
