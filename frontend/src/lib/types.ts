export type Category = 'B' | 'C' | 'D';
export type Status = 'in' | 'edge' | 'near' | 'outside';
export type Result = 'OK' | 'EXCEEDS' | 'VERIFY' | 'ERROR';

export interface Location {
  category: Category;
  basis: string;
  status: Status;
  d_id: number | null;
  boroname: string | null;
  dist_to_dc_line_ft: number | null;
  borderline: boolean;
  alternate_category: Category | null;
}

export interface CheckResult {
  id?: string | null;
  error?: string | null;
  address?: string;
  asset_type: string;
  asset_name?: string;
  lat: number;
  lon: number;
  location?: Location;
  exposure?: Category;
  risk_category?: string;
  wind_speed_mph?: number;
  height_ft?: number;
  kz?: number;
  pressure_psf?: number;
  capacity_psf?: number;
  ratio?: number;
  result: Result;
  alternate?: { exposure: Category; pressure_psf: number; ratio: number } | null;
  capacity_is_placeholder?: boolean;
  action?: string | null;
  source?: string | null;
}

export interface BatchResponse {
  summary: Partial<Record<Result, number>>;
  rows: CheckResult[];
}

export interface Asset {
  key: string;
  name: string;
  height_ft: number;
  risk_category: string;
  wind_speed_mph: number;
  kd: number;
  g: number;
  cf: number;
  rating: { wind_speed_mph?: number; exposure?: Category; pressure_psf?: number; basis?: string };
  rated_pressure_psf: number;
  placeholder: boolean;
  notes: string;
  source: string | null;
  action_if_exceeds: string | null;
}

export interface Meta {
  disclaimer: string;
  bc_mapped: boolean;
  buildings_available: boolean;
  d_bodies: number;
  stops: { gtfs_valid_from?: string; gtfs_valid_to?: string; gtfs_total_stops?: number };
  wind_speeds_mph: Record<string, number>;
  code_reference: string;
}

export interface GeocodeHit {
  label: string;
  borough: string | null;
  lat: number;
  lon: number;
}

export interface BoroughStats {
  boroname: string;
  d_bodies: number;
  bodies_with_stops: number;
  stops_in_d: number;
  of_which_within_300ft_of_DC_line: number;
  stops_outside_within_300ft: number;
}

export interface BodyStats {
  d_id: number;
  boroname: string;
  acres: number;
  stops_in_d: number;
  of_which_within_300ft_of_DC_line: number;
  stops_outside_within_300ft: number;
  routes_in_d: string;
}

export type FeatureCollection = GeoJSON.FeatureCollection;
