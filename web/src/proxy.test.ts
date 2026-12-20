/**
 * @jest-environment node
 */
import { NextRequest } from "next/server";
import { CLIENT_IP_HEADER, PROXY_KEY_HEADER, proxy, visitorIp } from "./proxy";

const ENV = { ...process.env };

/** NextResponse.rewrite records the target and the forwarded request headers on the response. */
function forwarded(res: Response) {
  const target = res.headers.get("x-middleware-rewrite");
  const header = (name: string) => res.headers.get(`x-middleware-request-${name}`);
  return { target, header };
}

function visit(path: string, headers: Record<string, string> = {}) {
  return new NextRequest(new URL(path, "https://mockmate.vercel.app"), { headers });
}

afterEach(() => {
  process.env = { ...ENV };
});

describe("proxy (production: Vercel → Cloud Run)", () => {
  beforeEach(() => {
    process.env.MOCKMATE_API_ORIGIN = "https://mockmate-api-abc.a.run.app/";
    process.env.MOCKMATE_PROXY_SECRET = "s3cret-value";
  });

  it("forwards /api/v1/* to the API with the path and query kept", () => {
    const { target } = forwarded(proxy(visit("/api/v1/sessions?limit=5", { "x-real-ip": "85.1.2.3" })));
    expect(target).toBe("https://mockmate-api-abc.a.run.app/api/v1/sessions?limit=5");
  });

  it("sends the visitor's IP with the shared secret, and the API's own host", () => {
    const { header } = forwarded(proxy(visit("/api/v1/auth/me", { "x-real-ip": "85.1.2.3" })));
    expect(header(CLIENT_IP_HEADER)).toBe("85.1.2.3");
    expect(header(PROXY_KEY_HEADER)).toBe("s3cret-value");
    expect(header("host")).toBe("mockmate-api-abc.a.run.app");
  });

  it("replaces a visitor's own copy of the headers instead of passing it on", () => {
    const { header } = forwarded(
      proxy(visit("/api/v1/sessions", { "x-real-ip": "85.1.2.3", [CLIENT_IP_HEADER]: "1.1.1.1", [PROXY_KEY_HEADER]: "guess" })),
    );
    expect(header(CLIENT_IP_HEADER)).toBe("85.1.2.3");
    expect(header(PROXY_KEY_HEADER)).toBe("s3cret-value");
  });

  it("sends no IP header at all when the secret is not configured", () => {
    delete process.env.MOCKMATE_PROXY_SECRET;
    const { header } = forwarded(proxy(visit("/api/v1/sessions", { "x-real-ip": "85.1.2.3", [CLIENT_IP_HEADER]: "1.1.1.1" })));
    expect(header(CLIENT_IP_HEADER)).toBeNull();
    expect(header(PROXY_KEY_HEADER)).toBeNull();
  });
});

describe("proxy (locally)", () => {
  it("does nothing when MOCKMATE_API_ORIGIN is unset: the browser calls the API directly", () => {
    delete process.env.MOCKMATE_API_ORIGIN;
    const res = proxy(visit("/api/v1/sessions"));
    expect(res.headers.get("x-middleware-rewrite")).toBeNull();
    expect(res.headers.get("x-middleware-next")).toBe("1");
  });
});

describe("visitorIp", () => {
  it("prefers x-real-ip, then the first x-forwarded-for entry", () => {
    expect(visitorIp(new Headers({ "x-real-ip": "85.1.2.3", "x-forwarded-for": "9.9.9.9" }))).toBe("85.1.2.3");
    expect(visitorIp(new Headers({ "x-forwarded-for": "91.4.5.6, 10.0.0.1" }))).toBe("91.4.5.6");
    expect(visitorIp(new Headers())).toBeNull();
  });
});
