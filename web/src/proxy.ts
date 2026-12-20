import { NextResponse, type NextRequest } from "next/server";

/**
 * Production only (docs/deploy.md, #80): forwards this site's /api/v1/* to the API on Cloud Run.
 *
 * The browser then talks to one site, so the httpOnly sign-in cookie is an ordinary first-party
 * SameSite=Lax cookie, which Safari and private windows keep (a cookie set by *.run.app for a
 * *.vercel.app page would be cross-site and blocked).
 *
 * Behind this proxy the API would see Vercel's address for every visitor, and all guests would
 * share one "1 session per 24 hours" cap. So the visitor's IP goes along in
 * x-mockmate-client-ip, next to x-mockmate-proxy-key: a secret only this proxy and the API hold.
 * The API trusts the IP only with the right secret (src/services/rate_limit.py::client_ip).
 *
 * Locally MOCKMATE_API_ORIGIN is unset, the browser calls the API directly, and this does nothing.
 */
export const CLIENT_IP_HEADER = "x-mockmate-client-ip";
export const PROXY_KEY_HEADER = "x-mockmate-proxy-key";

/** Vercel sets x-real-ip and x-forwarded-for itself and overwrites what the visitor sent. */
export function visitorIp(headers: Headers): string | null {
  const real = headers.get("x-real-ip")?.trim();
  if (real) return real;
  const first = headers.get("x-forwarded-for")?.split(",")[0]?.trim();
  return first || null;
}

export function proxy(request: NextRequest) {
  const origin = process.env.MOCKMATE_API_ORIGIN?.trim().replace(/\/$/, "");
  if (!origin) return NextResponse.next();

  const target = new URL(request.nextUrl.pathname + request.nextUrl.search, origin);
  const headers = new Headers(request.headers);
  // Never pass on a visitor's own copy of our headers; only this proxy sets them.
  headers.delete(CLIENT_IP_HEADER);
  headers.delete(PROXY_KEY_HEADER);
  headers.set("host", target.host);

  const secret = process.env.MOCKMATE_PROXY_SECRET?.trim();
  const ip = visitorIp(request.headers);
  if (secret && ip) {
    headers.set(CLIENT_IP_HEADER, ip);
    headers.set(PROXY_KEY_HEADER, secret);
  }
  return NextResponse.rewrite(target, { request: { headers } });
}

export const config = {
  matcher: "/api/v1/:path*",
};
