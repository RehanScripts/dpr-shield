import { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { raw } from '../api';

type Props = { id: string; total: number; page: number; quote: string; onPage: (n: number) => void; onClose: () => void };

/** The document side of the file. PDF pages arrive as pictures with the quote already highlighted. */
export default function PageViewer({ id, total, page, quote, onPage, onClose }: Props) {
  const { t } = useTranslation();
  const [image, setImage] = useState('');
  const [text, setText] = useState('');
  const [error, setError] = useState('');
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const stop = new AbortController();
    let url = '';
    setError('');
    raw(`/documents/${id}/pages/${page}?quote=${encodeURIComponent(quote)}`, stop.signal)
      .then(async (r) => {
        if (r.headers.get('content-type')?.startsWith('image/')) {
          url = URL.createObjectURL(await r.blob());
          setImage(url);
          setText('');
        } else {
          setText((await r.json()).text);
          setImage('');
        }
      })
      .catch((e) => e.name !== 'AbortError' && setError(e.message));
    return () => { stop.abort(); if (url) setTimeout(() => URL.revokeObjectURL(url), 1000); };
  }, [id, page, quote]);

  useEffect(() => { box.current?.querySelector('mark')?.scrollIntoView({ block: 'center' }); }, [text]);

  const at = quote ? text.replace(/\s+/g, ' ').indexOf(quote.replace(/\s+/g, ' ')) : -1;
  const flat = text.replace(/\s+/g, ' ');
  const length = quote.replace(/\s+/g, ' ').length;

  return (
    <aside className="viewer" aria-label={t('document')}>
      <div className="viewer-bar">
        <button onClick={() => onPage(page - 1)} disabled={page <= 1} aria-label={t('previous')}>‹</button>
        <span aria-live="polite">{t('pageOf', { n: page, total })}</span>
        <button onClick={() => onPage(page + 1)} disabled={page >= total} aria-label={t('next')}>›</button>
        <button className="viewer-close" onClick={onClose}>{t('close')}</button>
      </div>
      <div className="viewer-page" ref={box}>
        {error && <p role="alert" className="error">{error}</p>}
        {image && <img src={image} alt={`${t('page', { n: page })}${quote ? `. Highlighted: ${quote}` : ''}`} />}
        {text && <div className="viewer-text">{at < 0 ? text : <>{flat.slice(0, at)}<mark>{flat.slice(at, at + length)}</mark>{flat.slice(at + length)}</>}</div>}
      </div>
    </aside>
  );
}
