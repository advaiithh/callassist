/**
 * Typed `fetch` wrapper for the CallAssist API.
 *
 * Every response is checked against a type guard before the app sees it, so a
 * misbehaving server shows up as an `ApiError`, never as malformed data in the UI.
 * Error messages here are for developers; screens show their own translated text.
 */

/** A request to the API failed. `status` is `null` when the network itself failed. */
export class ApiError extends Error {
  readonly status: number | null;

  constructor(message: string, status: number | null, options?: ErrorOptions) {
    super(message, options);
    this.name = 'ApiError';
    this.status = status;
  }
}

/** Build an absolute API URL from a path such as `/api/health/`. */
export function apiUrl(path: string): string {
  const base = (import.meta.env.VITE_API_URL ?? '').replace(/\/+$/, '');
  const normalisedPath = path.startsWith('/') ? path : `/${path}`;
  return `${base}${normalisedPath}`;
}

/** GET a JSON resource and verify its shape with `isExpected`. */
export async function getJson<T>(
  path: string,
  isExpected: (value: unknown) => value is T,
  init: RequestInit = {},
): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set('Accept', 'application/json');

  let response: Response;
  try {
    response = await fetch(apiUrl(path), { ...init, headers });
  } catch (error) {
    throw new ApiError(`Network request to ${path} failed`, null, { cause: error });
  }

  if (!response.ok) {
    throw new ApiError(`${path} answered HTTP ${response.status}`, response.status);
  }

  let body: unknown;
  try {
    body = await response.json();
  } catch (error) {
    throw new ApiError(`${path} did not return JSON`, response.status, { cause: error });
  }

  if (!isExpected(body)) {
    throw new ApiError(`${path} returned an unexpected shape`, response.status);
  }
  return body;
}
