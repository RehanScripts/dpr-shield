import { DragEvent, useCallback, useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router-dom';
import { get, post, remove } from '../api';
import { useUser } from '../App';
import { day, Meter, Status } from '../components/Bits';
import type { DocRow, SystemInfo } from '../types';

const SAMPLE_NOTES: Record<string, string> = {
  '1_water_supply_with_errors.pdf': 'Water supply, Meghalaya. Seven planted contradictions.',
  '2_link_road_near_park.pdf': 'Link road, Assam. Figures agree, but the site is close to Kaziranga.',
  '3_health_centre_complete.pdf': 'Health centre, Tripura. Complete and consistent.',
  '4_team_bridge_sample.pdf': 'Yamuna bridge. The two-page sample from the first prototype.',
};

export default function Register() {
  const { t } = useTranslation();
  const user = useUser();
  const [docs, setDocs] = useState<DocRow[] | null>(null);
  const [system, setSystem] = useState<SystemInfo | null>(null);
  const [messages, setMessages] = useState<{ text: string; bad?: boolean }[]>([]);
  const [over, setOver] = useState(false);
  const [busy, setBusy] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const canUpload = user.role !== 'viewer';

  const load = useCallback(() => get<DocRow[]>('/documents').then(setDocs).catch((e) => setMessages([{ text: e.message, bad: true }])), []);
  useEffect(() => { load(); get<SystemInfo>('/system').then(setSystem).catch(() => undefined); }, [load]);

  const working = docs?.some((d) => d.status === 'queued' || d.status === 'processing');
  useEffect(() => {
    if (!working) return;
    const timer = setInterval(load, 1200);
    return () => clearInterval(timer);
  }, [working, load]);

  async function add(jobs: (() => Promise<{ filename: string; duplicate: boolean }>)[]) {
    setBusy(true);
    setMessages([]);
    for (const job of jobs) {
      try {
        const r = await job();
        if (r.duplicate) setMessages((m) => [...m, { text: `${r.filename} is already in the register.` }]);
      } catch (e) {
        setMessages((m) => [...m, { text: (e as Error).message, bad: true }]);
      }
      await load();
    }
    setBusy(false);
  }
  const files = (list: FileList | null) => list?.length && add([...list].map((f) => () => {
    const form = new FormData();
    form.append('file', f);
    return post('/documents', form);
  }));
  const drop = (e: DragEvent) => { e.preventDefault(); setOver(false); files(e.dataTransfer.files); };

  const done = docs?.filter((d) => d.status === 'done') ?? [];
  const count = (code: string) => done.filter((d) => d.outcome?.code === code).length;

  return (
    <div className="page">
      <h1>{t('register')}</h1>
      {done.length > 0 && (
        <p className="lead">{done.length} {done.length === 1 ? 'report' : 'reports'} read. {count('return')} to return, {count('clarify')} to clarify, {count('ready')} ready. {done.filter((d) => !d.decision).length} still need a decision.</p>
      )}

      {canUpload && (
        <section className={`drop ${over ? 'over' : ''}`} onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)} onDrop={drop}>
          <div>
            <h2>{t('upload')}</h2>
            <p>{t('uploadHint')} {system && `Up to ${system.max_upload_mb} MB each.`}</p>
          </div>
          <button className="primary" disabled={busy} onClick={() => input.current?.click()}>{t('choose')}</button>
          <input ref={input} type="file" multiple hidden accept=".pdf,.docx,.txt" onChange={(e) => { files(e.target.files); e.target.value = ''; }} />
        </section>
      )}
      <div aria-live="polite">{messages.map((m, i) => <p key={i} className={m.bad ? 'error' : 'info'}>{m.text}</p>)}</div>

      {docs && docs.length > 0 && (
        <div className="scroll">
          <table className="register">
            <thead><tr><th>{t('document')}</th><th>{t('cost')}</th><th>{t('contradictions')}</th><th>{t('checklist')}</th><th>{t('risk')}</th><th>{t('suggestion')}</th><th>{t('decision')}</th><th><span className="sr">{t('delete')}</span></th></tr></thead>
            <tbody>
              {docs.map((d) => (
                <tr key={d.id}>
                  <td className="name">
                    {d.status === 'done' ? <Link to={`/documents/${d.id}`}>{d.title ?? d.filename}</Link> : <strong>{d.filename}</strong>}
                    <small>{[d.state, d.pages && `${d.pages} pages`, day(d.created_at)].filter(Boolean).join(', ')}</small>
                  </td>
                  {d.status === 'done' ? (
                    <>
                      <td className="num">{d.cost ?? t('notFound')}</td>
                      <td className={`num ${d.contradictions ? 'bad' : ''}`}>{d.contradictions}</td>
                      <td><Meter value={d.completeness!} tone={d.completeness! >= 80 ? 'good' : d.completeness! >= 50 ? 'warn' : 'bad'} label={`${d.completeness}%`} /> {d.completeness}%</td>
                      <td><Status value={d.risk!.level} /></td>
                      <td><Status value={d.outcome!.code} /></td>
                      <td>{d.decision ? t(d.decision.decision) : <span className="quiet">None yet</span>}</td>
                    </>
                  ) : d.status === 'failed' ? (
                    <td colSpan={6}><span className="error">{d.error}</span> {canUpload && <button className="link" onClick={() => post(`/documents/${d.id}/retry`).then(load)}>{t('retry')}</button>}</td>
                  ) : (
                    <td colSpan={6}><span className="working">{d.stage ?? 'Waiting'}…</span></td>
                  )}
                  <td>{(user.role === 'admin' || (user.role === 'reviewer' && d.uploaded_by === user.email)) && d.status !== 'processing' && (
                    <button className="link" onClick={() => confirm(`Delete ${d.filename} and its review? This cannot be undone.`) && remove(`/documents/${d.id}`).then(load).catch((e) => setMessages([{ text: e.message, bad: true }]))}>{t('delete')}</button>)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {canUpload && system && system.samples.some((s) => !docs?.some((d) => d.filename === s)) && (
        <section className="samples">
          <h2>{docs?.length ? 'Sample reports' : 'Nothing here yet. Start with a sample report.'}</h2>
          <ul>
            {system.samples.filter((s) => !docs?.some((d) => d.filename === s)).map((s) => (
              <li key={s}><span>{SAMPLE_NOTES[s] ?? s}</span><button disabled={busy} onClick={() => add([() => post(`/samples/${s}`)])}>Add</button></li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
