// Adds DOM matchers such as toHaveAttribute and toBeInTheDocument to Jest's expect, and their types.
import "@testing-library/jest-dom";

// The App Router is not mounted in unit tests: give components a router they can call.
const useParamsMock = jest.fn(() => ({ id: "demo" }));
jest.mock("next/navigation", () => {
  const router = { push: jest.fn(), replace: jest.fn(), refresh: jest.fn(), back: jest.fn(), prefetch: jest.fn() };
  return {
    useRouter: () => router,
    usePathname: () => "/",
    useSearchParams: () => new URLSearchParams(),
    useParams: useParamsMock,
  };
});

// No test reaches the network. By default the API answers "not signed in"; a test that needs
// another answer replaces global.fetch itself.
beforeEach(() => {
  // Each test starts clean: no router calls or fetch calls left over from the one before.
  jest.clearAllMocks();
  useParamsMock.mockReturnValue({ id: "demo" });
  global.fetch = jest.fn(async () => ({
    ok: false,
    status: 401,
    json: async () => ({ error: "Not signed in.", field: "session" }),
  })) as unknown as typeof fetch;
});
