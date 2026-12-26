import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { get } from '../api';
import { day } from '../components/Bits';
import type { Bench, SystemInfo } from '../types';

export default function Guard() {
  const { t } = useTranslation();
  const [s, setS] = useState<SystemInfo | null>(null);
  const [error, setError] = useState('');
  useEffect(() => { get<SystemInfo>('/system').then(setS).catch((e) => setError(e.message)); }, []);
  const b = s?.benchmark;
  const rows: [string, Bench][] = b ? [['Finance (RAGShield)', b.ragshield.financial], ['Medical (RAGShield)', b.ragshield.medical], ['Legal (RAGShield)', b.ragshield.legal], ['DPR sentences, altered', b.dpr], ['DPR paraphrases, by hand', b.paraphrase]] : [];
  const pct = (x: number) => `${(100 * x).toFixed(1)}%`;
  return (
    <div className="page narrow">
      <h1>{t('guard')}</h1>
      <p className="lead">Nothing an AI model writes is shown until each sentence has been looked up in the document.</p>
      {error && <p role="alert" className="error">{error}</p>}
      <h2>How a sentence is checked</h2>
      <ol className="steps">
        <li>The passages that share the most meaningful words with the sentence are found.</li>
        <li>Every figure must appear in one of them, with its unit. ₹4,860 lakh matches ₹48.60 crore.</li>
        <li>Every name must appear too, and the passage must not say the opposite.</li>
        <li>A sentence that fails is struck out, with the reason and the page that contradicts it.</li>
      </ol>
      {b && (
        <>
          <h2>How well it works</h2>
          <p>Errors were planted in correct sentences, and the guard had to find them. The RAGShield rows use the hallucination training environment built by the team, with seeds {b.seeds} that were not used for tuning.</p>
          <div className="scroll"><table>
            <thead><tr><th>Test set</th><th className="num">Sentences</th><th className="num">Errors planted</th><th className="num">Caught</th><th className="num">Correct sentences wrongly flagged</th></tr></thead>
            <tbody>{rows.map(([n, x]) => <tr key={n}><td>{n}</td><td className="num">{x.claims.toLocaleString('en-IN')}</td><td className="num">{x.planted_errors.toLocaleString('en-IN')}</td><td className="num">{pct(x.recall)}</td><td className="num">{pct(x.false_alarm_rate)}</td></tr>)}</tbody>
          </table></div>
          <p className="quiet">{b.note} Measured on {day(b.date)}.</p>
        </>
      )}
      {s && (
        <>
          <h2>This server</h2>
          <dl className="facts">
            <div><dt>AI model</dt><dd>{s.ai.enabled ? `${s.ai.model} (${s.ai.provider})` : 'Off. Summaries and answers quote the document. Set LLM_API_KEY to turn it on.'}</dd></div>
            <div><dt>Scanned pages</dt><dd>{s.ocr ? 'Read with Tesseract OCR' : 'Cannot be read. Install Tesseract to turn this on.'}</dd></div>
            <div><dt>Checklist</dt><dd>Checked on {day(s.checklist.as_of)}. <a href={s.checklist.source_url} target="_blank" rel="noreferrer">{s.checklist.source}</a>. {s.checklist.note}</dd></div>
          </dl>
        </>
      )}
    </div>
  );
}
