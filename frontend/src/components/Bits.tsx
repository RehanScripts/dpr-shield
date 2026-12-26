import { useTranslation } from 'react-i18next';
import type { Evidence } from '../types';

export function Status({ value }: { value: string }) {
  const { t } = useTranslation();
  const tone = { met: 'good', pass: 'good', yes: 'good', low: 'good', ready: 'good', supported: 'good', partial: 'warn', medium: 'warn', possible: 'warn', clarify: 'warn', missing: 'bad', fail: 'bad', high: 'bad', return: 'bad' }[value] ?? 'none';
  const icon = { good: 'M3 8.500l3.500 3.500L13 5', warn: 'M8 3v6M8 12v.6', bad: 'M4 4l8 8M12 4l-8 8', none: 'M4 8h8' }[tone];
  return (
    <span className={`status ${tone}`}>
      <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true"><path d={icon} fill="none" stroke="currentColor" strokeWidth="2.400" strokeLinecap="round" /></svg>
      {t(value)}
    </span>
  );
}

export type Show = (e: Evidence) => void;

export function Cite({ evidence, show }: { evidence: Evidence | null | undefined; show: Show }) {
  const { t } = useTranslation();
  if (!evidence) return null;
  return <button className="cite" title={evidence.quote} onClick={() => show(evidence)}>{t('page', { n: evidence.page })}</button>;
}

export function Meter({ value, tone, label }: { value: number; tone: 'good' | 'warn' | 'bad'; label: string }) {
  return <span className={`meter ${tone}`} role="img" aria-label={label}><i style={{ width: `${Math.max(2, value)}%` }} /></span>;
}

export const day = (iso: string) => new Date(iso).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' });
