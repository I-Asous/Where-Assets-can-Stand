import type {
  Asset, BatchResponse, BodyStats, BoroughStats, CheckResult, FeatureCollection, GeocodeHit, Location, Meta,
} from './types';

const BASE = import.meta.env.VITE_API_BASE ?? '';

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(BASE + path, init);
  if (!res.ok) {
    let msg = res.statusText;
    try {
      const body = await res.json();
      msg = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail ?? body);
    } catch { /* not JSON */ }
    throw new ApiError(res.status, msg);
  }
  return res.json() as Promise<T>;
}

const qs = (p: Record<string, string | number | undefined>) =>
  new URLSearchParams(Object.entries(p).filter(([, v]) => v !== undefined).map(([k, v]) => [k, String(v)])).toString();

export const api = {
  meta: () => request<Meta>('/api/meta'),
  assets: () => request<Asset[]>('/api/assets'),
  exposure: (lat: number, lon: number, height_ft?: number) =>
    request<Location>(`/api/exposure?${qs({ lat, lon, height_ft })}`),
  check: (asset_type: string, lat: number, lon: number) =>
    request<CheckResult>('/api/check', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ asset_type, lat, lon }),
    }),
  batch: (file: File) => {
    const fd = new FormData();
    fd.append('file', file);
    return request<BatchResponse>('/api/check/batch', { method: 'POST', body: fd });
  },
  geocode: (q: string) => request<GeocodeHit[]>(`/api/geocode?${qs({ q })}`),
  zones: () => request<FeatureCollection>('/api/zones'),
  dcLine: () => request<FeatureCollection>('/api/dc-line'),
  bcZones: () => request<FeatureCollection>('/api/bc-zones'),
  stops: () => request<FeatureCollection>('/api/stops'),
  allStops: () => request<FeatureCollection>('/api/stops/all'),
  buildings: (bbox: [number, number, number, number]) =>
    request<FeatureCollection>(`/api/buildings?${qs({ bbox: bbox.map((n) => n.toFixed(6)).join(',') })}`),
  statsBorough: () => request<BoroughStats[]>('/api/stats/borough'),
  statsBody: () => request<BodyStats[]>('/api/stats/body'),
};
