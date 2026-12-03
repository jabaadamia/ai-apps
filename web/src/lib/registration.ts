/**
 * Hands the just-registered email from Create account to Sign in, so the person only types the
 * password. It goes through sessionStorage (this tab only), not the URL, so the email never lands
 * in browser history or server logs. It is cleared once the person signs in. If storage is
 * unavailable, Sign in just starts empty.
 */
const KEY = "mockmate:registered-email";

export function rememberRegisteredEmail(email: string): void {
  try {
    sessionStorage.setItem(KEY, email.trim());
  } catch {
    // private mode or storage disabled: nothing to hand over
  }
}

/** The email registered a moment ago in this tab, or null. */
export function readRegisteredEmail(): string | null {
  try {
    return sessionStorage.getItem(KEY) || null;
  } catch {
    return null;
  }
}

export function forgetRegisteredEmail(): void {
  try {
    sessionStorage.removeItem(KEY);
  } catch {
    // nothing stored
  }
}
