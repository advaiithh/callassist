import { z } from 'zod';

/**
 * "Use my current location": the phone's position (only after the citizen taps
 * and allows it) turned into an address and PIN code by OpenStreetMap's
 * Nominatim. The coordinates go only to Nominatim, rounded to about 11 metres,
 * and are never sent to CallAssist's server or stored. The server then picks
 * the local office from the PIN code or the town (backend/legal/local.py).
 */
export const NOMINATIM_REVERSE = 'https://nominatim.openstreetmap.org/reverse';

export type LocationProblem = 'unsupported' | 'denied' | 'unavailable' | 'lookupFailed';

export class LocationError extends Error {
  readonly problem: LocationProblem;

  constructor(problem: LocationProblem) {
    super(`location: ${problem}`);
    this.name = 'LocationError';
    this.problem = problem;
  }
}

export interface DetectedAddress {
  /** A postal address from the road up to the state, ready for the form. */
  address: string;
  /** The six-digit PIN code, when OpenStreetMap knows it. */
  pinCode: string | null;
  /** A short place name to show or add to the problem ("Panamaram, Wayanad, Kerala"). */
  place: string;
}

export interface LocationDeps {
  geolocation?: Geolocation | undefined;
  fetchFn?: typeof fetch;
}

const reverseSchema = z.object({
  address: z.record(z.string(), z.string()).optional(),
});

const PIN_CODE = /^[1-9][0-9]{5}$/;

/** The address parts Nominatim uses in India, from the most to the least specific. */
const ADDRESS_ORDER = [
  'house_number',
  'road',
  'neighbourhood',
  'suburb',
  'hamlet',
  'village',
  'town',
  'city',
  'county',
  'state_district',
  'state',
] as const;

function unique(values: (string | undefined)[]): string[] {
  const seen = new Set<string>();
  const kept: string[] = [];
  for (const value of values) {
    const cleaned = value?.trim();
    if (cleaned && !seen.has(cleaned.toLowerCase())) {
      seen.add(cleaned.toLowerCase());
      kept.push(cleaned);
    }
  }
  return kept;
}

/** Turn Nominatim's address parts into the form's address, PIN code and a short place name. */
export function formatAddress(parts: Record<string, string>): DetectedAddress {
  const postcode = (parts.postcode ?? '').replace(/\s+/g, '');
  const locality = parts.village ?? parts.town ?? parts.city ?? parts.hamlet ?? parts.suburb;
  return {
    address: unique(ADDRESS_ORDER.map((key) => parts[key])).join(', '),
    pinCode: PIN_CODE.test(postcode) ? postcode : null,
    place: unique([locality, parts.state_district ?? parts.county, parts.state]).join(', '),
  };
}

function currentPosition(geolocation: Geolocation): Promise<GeolocationPosition> {
  return new Promise((resolve, reject) => {
    geolocation.getCurrentPosition(
      resolve,
      (error) => {
        reject(
          new LocationError(error.code === error.PERMISSION_DENIED ? 'denied' : 'unavailable'),
        );
      },
      { enableHighAccuracy: true, timeout: 15_000, maximumAge: 60_000 },
    );
  });
}

/** Ask the phone where it is, then ask OpenStreetMap for the address there. */
export async function detectAddress(deps: LocationDeps = {}): Promise<DetectedAddress> {
  const geolocation =
    'geolocation' in deps
      ? deps.geolocation
      : typeof navigator !== 'undefined'
        ? navigator.geolocation
        : undefined;
  if (!geolocation) {
    throw new LocationError('unsupported');
  }
  const position = await currentPosition(geolocation);
  const query = new URLSearchParams({
    format: 'jsonv2',
    addressdetails: '1',
    zoom: '18',
    'accept-language': 'en',
    lat: position.coords.latitude.toFixed(4),
    lon: position.coords.longitude.toFixed(4),
  });
  const fetchFn = deps.fetchFn ?? fetch;
  let body: unknown;
  try {
    const response = await fetchFn(`${NOMINATIM_REVERSE}?${query.toString()}`, {
      headers: { Accept: 'application/json' },
    });
    if (!response.ok) {
      throw new LocationError('lookupFailed');
    }
    body = await response.json();
  } catch {
    throw new LocationError('lookupFailed');
  }
  const parsed = reverseSchema.safeParse(body);
  if (!parsed.success || !parsed.data.address) {
    throw new LocationError('lookupFailed');
  }
  const found = formatAddress(parsed.data.address);
  if (!found.address) {
    throw new LocationError('lookupFailed');
  }
  return found;
}
