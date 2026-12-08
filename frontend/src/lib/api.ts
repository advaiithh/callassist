/**
 * Typed `fetch` wrapper for the CallAssist API.
 *
 * - Every response is validated with a zod schema before the app sees it, so a
 *   misbehaving server shows up as an `ApiError`, never as malformed data in the UI.
 * - The signed-in user's Firebase ID token is attached automatically
 *   (`setTokenProvider` is called by `AuthProvider`).
 * - Error messages here are for developers; screens show their own translated text.
 */
import type { z } from 'zod';

/** One field problem reported by the API on a 400. */
export interface FieldError {
  field: string;
  message: string;
}

/** A request to the API failed. `status` is `null` when the network itself failed. */
export class ApiError extends Error {
  readonly status: number | null;
  readonly fieldErrors: FieldError[];

  constructor(
    message: string,
    status: number | null,
    options?: ErrorOptions & { fieldErrors?: FieldError[] },
  ) {
    super(message, options);
    this.name = 'ApiError';
    this.status = status;
    this.fieldErrors = options?.fieldErrors ?? [];
  }
}

type TokenProvider = () => Promise<string | null>;

let tokenProvider: TokenProvider = () => Promise.resolve(null);

/** Register how to get the current ID token (done once by `AuthProvider`). */
export function setTokenProvider(provider: TokenProvider): void {
  tokenProvider = provider;
}

/** Build an absolute API URL from a path such as `/api/health/`. */
export function apiUrl(path: string): string {
  const base = (import.meta.env.VITE_API_URL ?? '').replace(/\/+$/, '');
  const normalisedPath = path.startsWith('/') ? path : `/${path}`;
  return `${base}${normalisedPath}`;
}

export interface RequestOptions {
  method?: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE';
  /** A JSON-serialisable value, or `FormData` for uploads (sent as multipart). */
  body?: unknown;
  signal?: AbortSignal;
  headers?: HeadersInit;
}

/**
 * Low-level call: attaches the ID token, encodes the body, and maps network
 * failures to `ApiError`. Returns the raw `Response` (for audio and other
 * non-JSON answers).
 */
export async function apiFetch(path: string, options: RequestOptions = {}): Promise<Response> {
  const headers = new Headers(options.headers);
  headers.set('Accept', 'application/json');
  const token = await tokenProvider();
  if (token) {
    headers.set('Authorization', `Bearer ${token}`);
  }
  const init: RequestInit = { method: options.method ?? 'GET', headers };
  if (options.body instanceof FormData) {
    init.body = options.body; // the browser sets the multipart boundary
  } else if (options.body !== undefined) {
    headers.set('Content-Type', 'application/json');
    init.body = JSON.stringify(options.body);
  }
  if (options.signal) {
    init.signal = options.signal;
  }
  try {
    return await fetch(apiUrl(path), init);
  } catch (error) {
    throw new ApiError(`Network request to ${path} failed`, null, { cause: error });
  }
}

function isFieldError(value: unknown): value is FieldError {
  if (typeof value !== 'object' || value === null) {
    return false;
  }
  const candidate = value as Record<string, unknown>;
  return typeof candidate.field === 'string' && typeof candidate.message === 'string';
}

function readFieldErrors(body: unknown): FieldError[] {
  if (typeof body !== 'object' || body === null || !('errors' in body)) {
    return [];
  }
  const errors: unknown = body.errors;
  return Array.isArray(errors) ? errors.filter(isFieldError) : [];
}

/**
 * Call the API and validate the JSON answer with `schema`.
 * Pass `schema: null` for endpoints that answer `204 No Content`.
 */
export async function apiRequest<S extends z.ZodType>(
  path: string,
  schema: S,
  options?: RequestOptions,
): Promise<z.infer<S>>;
export async function apiRequest(
  path: string,
  schema: null,
  options?: RequestOptions,
): Promise<undefined>;
export async function apiRequest(
  path: string,
  schema: z.ZodType | null,
  options: RequestOptions = {},
): Promise<unknown> {
  const response = await apiFetch(path, options);

  if (response.status === 204 || schema === null) {
    if (!response.ok) {
      throw new ApiError(`${path} answered HTTP ${response.status}`, response.status);
    }
    return undefined;
  }

  let body: unknown;
  try {
    body = await response.json();
  } catch (error) {
    throw new ApiError(`${path} did not return JSON`, response.status, { cause: error });
  }

  if (!response.ok) {
    throw new ApiError(`${path} answered HTTP ${response.status}`, response.status, {
      fieldErrors: readFieldErrors(body),
    });
  }

  const parsed = schema.safeParse(body);
  if (!parsed.success) {
    throw new ApiError(`${path} returned an unexpected shape`, response.status, {
      cause: parsed.error,
    });
  }
  return parsed.data;
}
