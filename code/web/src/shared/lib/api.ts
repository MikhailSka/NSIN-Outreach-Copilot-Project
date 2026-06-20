// API base URLs. The server (RSC / Server Actions) reaches the backend over the
// Docker network; the browser reaches it via localhost.
export const serverApiBase = process.env.API_INTERNAL_BASE ?? "http://localhost:8000";
export const publicApiBase = process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000";

/**
 * Build an absolute backend URL for a server-side fetch (RSC / Server Actions),
 * using the internal Docker-network base. `path` should start with "/".
 */
export function apiUrl(path: string): string {
  const base = serverApiBase.replace(/\/$/, "");
  return `${base}${path.startsWith("/") ? path : `/${path}`}`;
}

/**
 * Build an absolute backend URL the BROWSER can navigate to (e.g. an OAuth
 * full-page redirect), using the public localhost base. `path` should start with "/".
 */
export function publicApiUrl(path: string): string {
  const base = publicApiBase.replace(/\/$/, "");
  return `${base}${path.startsWith("/") ? path : `/${path}`}`;
}

export async function getHealth(): Promise<string> {
  try {
    const res = await fetch(`${serverApiBase}/health`, { cache: "no-store" });
    if (!res.ok) return "unreachable";
    const data = (await res.json()) as { status?: string };
    return data.status ?? "unknown";
  } catch {
    return "unreachable";
  }
}
