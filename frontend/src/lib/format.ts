import type { Category, Result, Status } from './types';

export const ft = (n: number | null | undefined) => (n == null ? '—' : `${Math.round(n).toLocaleString()} FT`);
export const psf = (n: number | null | undefined) => (n == null ? '—' : `${n.toFixed(1)} PSF`);
export const pct = (n: number | null | undefined) => (n == null ? '—' : `${Math.round(n * 100)}%`);

export const yyyymmdd = (s?: string) =>
  s && /^\d{8}$/.test(s) ? `${s.slice(0, 4)}-${s.slice(4, 6)}-${s.slice(6)}` : s ?? '—';

export const CATEGORY_TEXT: Record<Category, string> = {
  B: 'Sheltered urban terrain',
  C: 'Open terrain / near shore',
  D: 'Coastal: highest wind',
};

export const STATUS_TEXT: Record<Status, string> = {
  in: 'Inside D',
  edge: 'Inside D · ≤300 ft from D/C line',
  near: 'Outside D · ≤300 ft from D/C line',
  outside: 'Outside D',
};

export const RESULT_TEXT: Record<Result, string> = {
  OK: 'Within rated capacity',
  EXCEEDS: 'Exceeds rated capacity',
  VERIFY: 'Borderline: verify in field',
  ERROR: 'Could not check',
};
