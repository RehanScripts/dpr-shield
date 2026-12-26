import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { get } from '../api';
import { day } from '../components/Bits';
import type { Scheme } from '../types';

export default function Schemes() {
  const { t } = useTranslation();
  const [data, setData] = useState<{ as_of: string; note: string; schemes: Scheme[] } | null>(null);
  const [error, setError] = useState('');
  useEffect(() => { get<typeof data>('/schemes').then(setData).catch((e) => setError(e.message)); }, []);
  return (
    <div className="page narrow">
      <h1>{t('schemes')}</h1>
      {error && <p role="alert" className="error">{error}</p>}
      {data && <p className="lead">Each report is compared with these schemes. Last checked on {day(data.as_of)}.</p>}
      {data?.schemes.map((s) => (
        <article key={s.id} className="scheme">
          <h2>{s.name}</h2>
          <p>{s.summary}</p>
          <dl className="facts"><div><dt>Ministry</dt><dd>{s.ministry}</dd></div><div><dt>Funding</dt><dd>{s.funding}</dd></div><div><dt>Period</dt><dd>{s.period}</dd></div><div><dt>Note</dt><dd>{s.caveat}</dd></div></dl>
          <p>{s.sources.map((u, i) => <a key={u} href={u} target="_blank" rel="noreferrer">Source {i + 1}: {new URL(u).hostname}</a>)}</p>
        </article>
      ))}
    </div>
  );
}
