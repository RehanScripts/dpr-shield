import { FormEvent, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { get, post, token } from '../api';
import { LanguagePicker } from '../App';
import type { User } from '../types';

export default function Login({ onSignIn }: { onSignIn: (u: User) => void }) {
  const { t } = useTranslation();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [demo, setDemo] = useState(false);
  useEffect(() => { get<{ demo: boolean }>('/health').then((h) => setDemo(h.demo)).catch((e) => setError(e.message)); }, []);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      const r = await post<{ token: string; user: User }>('/login', { email, password });
      token.set(r.token);
      onSignIn(r.user);
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  }

  return (
    <div className="login">
      <section className="login-text">
        <img src="/mark.svg" alt="" width="52" height="52" />
        <h1>Find the page where a project report contradicts itself.</h1>
        <p>DPR Shield reads a Detailed Project Report, checks the figures against each other and against the PM-DevINE guidelines, and shows you the line behind every finding.</p>
        <p className="specimen" aria-hidden="true">
          <span>The total project cost is <mark>₹48.60 crore</mark>.</span>
          <span>The estimated cost of the project is <mark>₹46.80 crore</mark>.</span>
        </p>
      </section>
      <form className="login-form" onSubmit={submit}>
        <h2>{t('signIn')}</h2>
        <label>{t('email')}<input type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} /></label>
        <label>{t('password')}<input type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} /></label>
        {error && <p role="alert" className="error">{error}</p>}
        <button className="primary" disabled={busy}>{t('signIn')}</button>
        {demo && <p className="quiet">For the demo, use reviewer@demo.local with the password review123.</p>}
        <LanguagePicker />
      </form>
      <footer>Prototype. Not an official government website.</footer>
    </div>
  );
}
