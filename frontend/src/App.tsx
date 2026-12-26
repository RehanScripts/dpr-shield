import { createContext, lazy, Suspense, useContext, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Navigate, NavLink, Route, Routes } from 'react-router-dom';
import { get, token } from './api';
import Guard from './pages/Guard';
import Login from './pages/Login';
import Register from './pages/Register';
import Schemes from './pages/Schemes';
import type { User } from './types';

const Review = lazy(() => import('./pages/Review'));
const UserContext = createContext<User | null>(null);
export const useUser = () => useContext(UserContext)!;

export function LanguagePicker() {
  const { t, i18n } = useTranslation();
  return (
    <select aria-label={t('language')} value={i18n.language} onChange={(e) => i18n.changeLanguage(e.target.value)}>
      <option value="en">English</option><option value="hi">हिन्दी</option><option value="as">অসমীয়া</option>
    </select>
  );
}

export default function App() {
  const { t } = useTranslation();
  const [user, setUser] = useState<User | null>(null);
  const [checking, setChecking] = useState(Boolean(token.get()));

  useEffect(() => {
    if (token.get()) get<User>('/me').then(setUser).catch(() => undefined).finally(() => setChecking(false));
    const out = () => setUser(null);
    window.addEventListener('signed-out', out);
    return () => window.removeEventListener('signed-out', out);
  }, []);

  if (checking) return null;
  if (!user) return <Login onSignIn={setUser} />;

  return (
    <UserContext.Provider value={user}>
      <a className="skip" href="#main">Skip to content</a>
      <header className="bar">
        <NavLink to="/" className="brand"><img src="/mark.svg" alt="" width="26" height="26" />DPR Shield</NavLink>
        <nav aria-label="Main">
          <NavLink to="/" end>{t('register')}</NavLink>
          <NavLink to="/schemes">{t('schemes')}</NavLink>
          <NavLink to="/guard">{t('guard')}</NavLink>
        </nav>
        <div className="bar-end">
          <LanguagePicker />
          <span className="who">{user.name}</span>
          <button className="link" onClick={() => { token.clear(); setUser(null); }}>{t('signOut')}</button>
        </div>
      </header>
      <main id="main">
        <Suspense fallback={<p className="wait">Opening…</p>}>
          <Routes>
            <Route path="/" element={<Register />} />
            <Route path="/documents/:id" element={<Review />} />
            <Route path="/schemes" element={<Schemes />} />
            <Route path="/guard" element={<Guard />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </Suspense>
      </main>
      <footer>Prototype for reviewing Detailed Project Reports. Not an official government website.</footer>
    </UserContext.Provider>
  );
}
