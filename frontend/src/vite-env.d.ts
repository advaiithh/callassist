/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Backend base URL. Empty in development, where Vite proxies `/api` to Django. */
  readonly VITE_API_URL?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
