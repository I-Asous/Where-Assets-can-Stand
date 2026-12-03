import type { CheckResult } from './types';

export const RESULT_COLUMNS = [
  'id', 'asset_type', 'lat', 'lon', 'address', 'result', 'exposure', 'status', 'd_id', 'boroname',
  'dist_to_dc_line_ft', 'pressure_psf', 'capacity_psf', 'ratio', 'alternate_exposure', 'alternate_ratio',
  'capacity_is_placeholder', 'basis', 'action', 'error',
] as const;

type Row = Record<(typeof RESULT_COLUMNS)[number], unknown>;

/** Same columns as the API's ?format=csv, so downloads match either way. */
export function flatten(r: CheckResult): Row {
  const loc = r.location;
  return {
    id: r.id, asset_type: r.asset_type, lat: r.lat, lon: r.lon, address: r.address, result: r.result,
    exposure: r.exposure, status: loc?.status, d_id: loc?.d_id, boroname: loc?.boroname,
    dist_to_dc_line_ft: loc?.dist_to_dc_line_ft, pressure_psf: r.pressure_psf, capacity_psf: r.capacity_psf,
    ratio: r.ratio, alternate_exposure: r.alternate?.exposure, alternate_ratio: r.alternate?.ratio,
    capacity_is_placeholder: r.capacity_is_placeholder, basis: loc?.basis, action: r.action, error: r.error,
  };
}

export function cell(v: unknown): string {
  if (v === null || v === undefined) return '';
  const s = String(v);
  return /[",\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

export function toCsv(rows: Record<string, unknown>[], columns: readonly string[]): string {
  return [columns.join(','), ...rows.map((r) => columns.map((c) => cell(r[c])).join(','))].join('\n') + '\n';
}

export function resultsCsv(rows: CheckResult[]): string {
  return toCsv(rows.map(flatten), RESULT_COLUMNS);
}

export const SAMPLE_CSV =
  'id,asset_type,lat,lon,address\n' +
  'shelter-01,bus_shelter,40.8547,-73.7910,\n' +
  'pole-07,bus_stop_pole_epaper,40.647292,-74.081124,\n' +
  'pole-08,bus_stop_pole_epaper,40.8466,-73.7868,\n' +
  'kiosk-12,info_kiosk,40.7549,-73.9840,\n' +
  'sign-03,wayfinding_sign,,,55 Water St Manhattan\n';

export function download(filename: string, text: string, type = 'text/csv') {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const a = Object.assign(document.createElement('a'), { href: url, download: filename });
  a.click();
  URL.revokeObjectURL(url);
}
