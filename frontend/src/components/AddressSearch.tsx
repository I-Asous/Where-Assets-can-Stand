import { useEffect, useId, useRef, useState } from 'react';
import { api } from '../lib/api';
import type { GeocodeHit } from '../lib/types';

export default function AddressSearch({ onPick }: { onPick: (hit: GeocodeHit) => void }) {
  const [q, setQ] = useState('');
  const [hits, setHits] = useState<GeocodeHit[]>([]);
  const [active, setActive] = useState(0);
  const [err, setErr] = useState<string | null>(null);
  const listId = useId();
  const seq = useRef(0);
  const picked = useRef(false); // filling in the chosen label must not trigger a new search

  useEffect(() => {
    if (picked.current) { picked.current = false; return; }
    if (q.trim().length < 3) { setHits([]); return; }
    const n = ++seq.current;
    const t = setTimeout(async () => {
      try {
        const res = await api.geocode(q.trim());
        if (n === seq.current) { setHits(res); setActive(0); setErr(null); }
      } catch (e) {
        if (n === seq.current) { setHits([]); setErr((e as Error).message); }
      }
    }, 250);
    return () => clearTimeout(t);
  }, [q]);

  const pick = (h: GeocodeHit) => { picked.current = true; seq.current++; onPick(h); setQ(h.label); setHits([]); };

  return (
    <div className="search">
      <input
        className="input" type="search" placeholder="Address, e.g. 55 Water St Manhattan" value={q}
        onChange={(e) => setQ(e.target.value)}
        role="combobox" aria-expanded={hits.length > 0} aria-controls={listId} aria-autocomplete="list"
        aria-label="Search an NYC address"
        onKeyDown={(e) => {
          if (!hits.length) return;
          if (e.key === 'ArrowDown') { e.preventDefault(); setActive((a) => Math.min(a + 1, hits.length - 1)); }
          if (e.key === 'ArrowUp') { e.preventDefault(); setActive((a) => Math.max(a - 1, 0)); }
          if (e.key === 'Enter') { e.preventDefault(); pick(hits[active]); }
          if (e.key === 'Escape') setHits([]);
        }}
      />
      {hits.length > 0 && (
        <ul className="search-results" id={listId} role="listbox">
          {hits.map((h, i) => (
            <li key={`${h.label}-${i}`}>
              <button type="button" role="option" aria-selected={i === active} onClick={() => pick(h)}>
                {h.label}
              </button>
            </li>
          ))}
        </ul>
      )}
      {err && <p className="small" style={{ color: 'var(--exceeds)', margin: '6px 0 0' }}>{err}</p>}
    </div>
  );
}
