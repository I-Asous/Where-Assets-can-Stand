import { useEffect, useState } from 'react';
import { api } from './lib/api';
import { yyyymmdd } from './lib/format';
import type { Asset, Meta } from './lib/types';
import BatchPage from './pages/BatchPage';
import CheckPage from './pages/CheckPage';
import ExplorePage from './pages/ExplorePage';
import MethodPage from './pages/MethodPage';

const TABS = [
  { id: 'map', label: 'Map' },
  { id: 'explore', label: 'Explore' },
  { id: 'download', label: 'Download' },
  { id: 'about', label: 'About' },
] as const;
type Tab = (typeof TABS)[number]['id'];

// Old tab addresses still open the right page.
const ALIASES: Record<string, Tab> = { check: 'map', batch: 'download', method: 'about' };

const fromHash = (): Tab => {
  const h = window.location.hash.replace('#/', '').replace('#', '');
  return (TABS.find((t) => t.id === h)?.id ?? ALIASES[h] ?? 'map') as Tab;
};

export default function App() {
  const [tab, setTab] = useState<Tab>(fromHash);
  const [assets, setAssets] = useState<Asset[]>([]);
  const [meta, setMeta] = useState<Meta | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    const on = () => setTab(fromHash());
    window.addEventListener('hashchange', on);
    return () => window.removeEventListener('hashchange', on);
  }, []);

  useEffect(() => {
    Promise.all([api.assets(), api.meta()])
      .then(([a, m]) => { setAssets(a); setMeta(m); })
      .catch((e) => setErr(`API unreachable: ${(e as Error).message}`));
  }, []);

  return (
    <div className="app">
      <header className="masthead">
        {/* Official NYC DOT logo goes here if/when brand assets are provided. */}
        <div className="brand-slot" aria-hidden="true">NYC<br />DOT</div>
        <div className="masthead-title">
          <h1>Where Assets Can Stand</h1>
          <p>Wind exposure &amp; street-asset wind-load screening</p>
        </div>
        <div className="masthead-code">BC §1609.4.3</div>
      </header>

      <nav className="tabs" aria-label="Sections">
        {TABS.map((t) => (
          <a key={t.id} href={`#/${t.id}`} aria-current={tab === t.id ? 'page' : undefined}>{t.label}</a>
        ))}
      </nav>

      <main>
        {err && <div className="error-box" style={{ margin: 16 }}>{err}</div>}
        {tab === 'map' && <CheckPage assets={assets} meta={meta} />}
        {tab === 'download' && <BatchPage assets={assets} />}
        {tab === 'explore' && <ExplorePage />}
        {tab === 'about' && <MethodPage assets={assets} meta={meta} />}
      </main>

      <footer className="footer">
        <strong>Screening tool</strong>
        <span>Not an official DOB exposure determination. Edge/near results are borderline: verify in the field.</span>
        <span className="asof">GTFS {yyyymmdd(meta?.stops.gtfs_valid_from)} → {yyyymmdd(meta?.stops.gtfs_valid_to)}</span>
      </footer>
    </div>
  );
}
