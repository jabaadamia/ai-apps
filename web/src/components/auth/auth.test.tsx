import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { useRouter } from "next/navigation";
import { AccountClient } from "@/components/account/account-client";
import { AccountMenu, initials } from "@/components/account-menu";
import { CreateAccountForm, passwordHint } from "@/components/auth/create-account-form";
import { SignInForm } from "@/components/auth/sign-in-form";

const ALICE = { id: "u1", name: "Alice Example", email: "alice@example.com" };

/** Make the API answer each request in turn with (status, body). */
function answers(...replies: Array<[number, unknown]>) {
  const fetchMock = jest.fn();
  for (const [status, body] of replies) {
    fetchMock.mockResolvedValueOnce({ ok: status < 400, status, json: async () => body });
  }
  global.fetch = fetchMock as unknown as typeof fetch;
  return fetchMock;
}

function type(label: string, value: string) {
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
}

describe("Sign in", () => {
  it("posts the email and password with the cookie allowed, then goes to Practice", async () => {
    const fetchMock = answers([200, ALICE]);
    render(<SignInForm />);
    type("Email", "alice@example.com");
    type("Password", "correct horse battery");
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));

    await waitFor(() => expect(useRouter().push).toHaveBeenCalledWith("/"));
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("http://localhost:8000/api/v1/auth/login");
    expect(init).toMatchObject({ method: "POST", credentials: "include" });
    expect(JSON.parse(init.body)).toEqual({ email: "alice@example.com", password: "correct horse battery" });
  });

  it("is fresh again after a successful sign-in, because Next.js keeps the page alive for the next visit", async () => {
    answers([200, ALICE]);
    render(<SignInForm />);
    type("Email", "alice@example.com");
    type("Password", "correct horse battery");
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    await waitFor(() => expect(useRouter().push).toHaveBeenCalledWith("/"));
    // Not stuck on "Signing in…", and the password is not left in the hidden page.
    expect(screen.getByRole("button", { name: "Sign in" })).toBeEnabled();
    expect(screen.getByLabelText("Password")).toHaveValue("");
  });

  it("shows the server's message when the email or password is wrong, and lets the person retry", async () => {
    answers([401, { error: "Email or password is incorrect.", field: "password" }]);
    render(<SignInForm />);
    type("Email", "alice@example.com");
    type("Password", "wrong password!");
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Email or password is incorrect.");
    expect(screen.getByRole("button", { name: "Sign in" })).toBeEnabled();
    expect(useRouter().push).not.toHaveBeenCalledWith("/");
  });

  it("names the API address and what to do when there is no answer at all", async () => {
    global.fetch = jest.fn().mockRejectedValue(new TypeError("Failed to fetch")) as unknown as typeof fetch;
    render(<SignInForm />);
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Can't reach the MockMate API at http://localhost:8000. Make sure it's running (make run) and try again.",
    );
  });

  it("recognises when another app, not MockMate, answers on the API's port", async () => {
    answers([401, { error: { code: "wrong_login", message: "The email or the password is wrong." } }]);
    render(<SignInForm />);
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Something other than MockMate answered at http://localhost:8000. Check that nothing else is using that port.",
    );
  });

  it("shows the server's own message when MockMate itself is having trouble", async () => {
    answers([503, { error: "Sign-in is unavailable right now. Try again in a moment." }]);
    render(<SignInForm />);
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Sign-in is unavailable right now.");
  });
});

describe("Create account", () => {
  function fillAndSubmit() {
    type("Name", "Alice Example");
    type("Email", "alice@example.com");
    type("Password", "correct horse battery");
    fireEvent.click(screen.getByRole("checkbox", { name: /practice only/ }));
    fireEvent.click(screen.getByRole("button", { name: "Create account" }));
  }

  it("registers without signing in, then sends the person to Sign in with the email handed over", async () => {
    const fetchMock = answers([201, ALICE]);
    render(<CreateAccountForm />);
    fillAndSubmit();
    await waitFor(() => expect(useRouter().push).toHaveBeenCalledWith("/sign-in"));
    expect(sessionStorage.getItem("mockmate:registered-email")).toBe("alice@example.com");
    expect(fetchMock.mock.calls[0][0]).toBe("http://localhost:8000/api/v1/auth/register");
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({
      name: "Alice Example",
      email: "alice@example.com",
      password: "correct horse battery",
    });
  });

  it("is fresh again after registering, so a later visit is not stuck on \"Creating account…\"", async () => {
    answers([201, ALICE]);
    render(<CreateAccountForm />);
    fillAndSubmit();
    await waitFor(() => expect(useRouter().push).toHaveBeenCalledWith("/sign-in"));
    expect(screen.getByRole("button", { name: "Create account" })).toBeDisabled(); // waits for the checkbox again
    expect(screen.getByRole("checkbox", { name: /practice only/ })).not.toBeChecked();
    expect(screen.getByLabelText("Password")).toHaveValue("");
    expect(screen.getByLabelText("Email")).toHaveValue("");
  });

  it("puts the error under the field the server names", async () => {
    answers([409, { error: "An account with this email already exists. Sign in instead.", field: "email" }]);
    render(<CreateAccountForm />);
    fillAndSubmit();
    expect(await screen.findByRole("alert")).toHaveTextContent("An account with this email already exists.");
    expect(screen.getByLabelText("Email")).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByLabelText("Name")).not.toHaveAttribute("aria-invalid");
  });
});

describe("Password rule: at least 12 characters", () => {
  it("counts down to 12, then says plainly that it is long enough", () => {
    expect(passwordHint("")).toEqual({ text: "At least 12 characters", met: false });
    expect(passwordHint("abcde")).toEqual({ text: "7 more characters needed", met: false });
    expect(passwordHint("a".repeat(11))).toEqual({ text: "1 more character needed", met: false });
    expect(passwordHint("a".repeat(12))).toEqual({ text: "✓ Long enough · add numbers or symbols to make it stronger", met: true });
    expect(passwordHint("a".repeat(13))).toMatchObject({ met: true });
    expect(passwordHint("Abcdefghij12")).toEqual({ text: "✓ Long enough · Strong", met: true });
    expect(passwordHint("Abcdefghijkl-123")).toEqual({ text: "✓ Long enough · Very strong", met: true });
  });

  it("shows the live hint as the person types", () => {
    render(<CreateAccountForm />);
    type("Password", "short");
    expect(screen.getByText("7 more characters needed")).toBeInTheDocument();
    type("Password", "thirteen chars");
    expect(screen.getByText(/✓ Long enough/)).toBeInTheDocument();
  });

  it("refuses an 11-character password on the spot, without calling the API", () => {
    const fetchMock = answers();
    render(<CreateAccountForm />);
    type("Name", "Alice Example");
    type("Email", "alice@example.com");
    type("Password", "a".repeat(11));
    fireEvent.click(screen.getByRole("checkbox", { name: /practice only/ }));
    fireEvent.click(screen.getByRole("button", { name: "Create account" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Use at least 12 characters.");
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("sends a 12-character password as typed", async () => {
    const fetchMock = answers([201, ALICE]);
    render(<CreateAccountForm />);
    type("Name", "Alice Example");
    type("Email", "alice@example.com");
    type("Password", "a".repeat(12));
    fireEvent.click(screen.getByRole("checkbox", { name: /practice only/ }));
    fireEvent.click(screen.getByRole("button", { name: "Create account" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    expect(JSON.parse(fetchMock.mock.calls[0][1].body).password).toBe("a".repeat(12));
  });
});

describe("Sign in after registering", () => {
  afterEach(() => sessionStorage.clear());

  it("says the account was created and fills in its email; signing in clears it", async () => {
    sessionStorage.setItem("mockmate:registered-email", "alice@example.com");
    answers([200, ALICE]);
    render(<SignInForm />);
    expect(screen.getByRole("status")).toHaveTextContent("Account created. Sign in with your email and password.");
    expect(screen.getByLabelText("Email")).toHaveValue("alice@example.com");
    expect(screen.getByLabelText("Password")).toHaveValue("");

    type("Password", "correct horse battery");
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    await waitFor(() => expect(useRouter().push).toHaveBeenCalledWith("/"));
    expect(sessionStorage.getItem("mockmate:registered-email")).toBeNull();
  });

  it("starts empty and quiet when nobody just registered", () => {
    render(<SignInForm />);
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
    expect(screen.getByLabelText("Email")).toHaveValue("");
  });
});

describe("Account menu", () => {
  it("offers Sign in when nobody is signed in", async () => {
    render(<AccountMenu />);
    expect(await screen.findByRole("link", { name: "Sign in" })).toHaveAttribute("href", "/sign-in");
  });

  it("shows the signed-in person's initials, links to /account and /reports without exposing delete in the menu, and signs out on the server", async () => {
    const fetchMock = answers([200, ALICE], [204, null]);
    render(<AccountMenu />);
    const avatar = await screen.findByRole("button", { name: "Account: Alice Example" });
    expect(avatar).toHaveTextContent("AE");

    fireEvent.click(avatar);
    const menu = screen.getByRole("menu");
    expect(menu).toHaveTextContent("alice@example.com");
    expect(screen.getByRole("menuitem", { name: "Profile & settings" })).toHaveAttribute("href", "/account");
    expect(screen.getByRole("menuitem", { name: "Sessions & reports" })).toHaveAttribute("href", "/reports");
    expect(screen.queryByRole("menuitem", { name: /Delete account/i })).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("menuitem", { name: "Sign out" }));

    expect(await screen.findByRole("link", { name: "Sign in" })).toBeInTheDocument();
    expect(fetchMock.mock.calls[1][0]).toBe("http://localhost:8000/api/v1/auth/logout");
    expect(fetchMock.mock.calls[1][1]).toMatchObject({ method: "POST", credentials: "include" });
  });

  it("makes initials from the first two words", () => {
    expect(initials("Alice Example")).toBe("AE");
    expect(initials("  jumber   phkhakadze  extra ")).toBe("JP");
    expect(initials("Cher")).toBe("C");
  });
});

describe("Account page (/account) danger zone", () => {
  async function openDelete() {
    const trigger = await screen.findByRole("button", { name: "Delete account" });
    fireEvent.click(trigger);
    return screen.getByRole("dialog", { name: "Delete account" });
  }

  it("deletes the account only after the password and an explicit confirm click, then goes home signed out", async () => {
    const fetchMock = answers([200, ALICE], [200, { sessions: [], total: 0 }], [204, null]);
    render(<AccountClient />);
    await openDelete();
    expect(fetchMock).toHaveBeenCalledTimes(2); // opening the confirmation sends nothing

    const confirm = screen.getByRole("button", { name: "Delete account" });
    expect(confirm).toBeDisabled(); // no password yet
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "correct horse battery" } });
    expect(confirm).toBeEnabled();
    fireEvent.click(confirm);

    expect(await screen.findByText(/Sign in to manage your profile/i)).toBeInTheDocument();
    const [url, init] = fetchMock.mock.calls[2];
    expect(url).toBe("http://localhost:8000/api/v1/auth/me");
    expect(init).toMatchObject({ method: "DELETE", credentials: "include" });
    expect(JSON.parse(init.body)).toEqual({ password: "correct horse battery" });
    expect(useRouter().push).toHaveBeenCalledWith("/");
    expect(useRouter().refresh).toHaveBeenCalled();
  });

  it("keeps the account and shows the server's message when the password is wrong", async () => {
    answers(
      [200, ALICE],
      [200, { sessions: [], total: 0 }],
      [401, { error: "That password is incorrect. Your account was not deleted.", field: "password" }],
    );
    render(<AccountClient />);
    await openDelete();
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "not my password" } });
    fireEvent.click(screen.getByRole("button", { name: "Delete account" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("That password is incorrect. Your account was not deleted.");
    expect(screen.getByRole("dialog", { name: "Delete account" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Delete account" })).toBeEnabled(); // the person can retry
    expect(useRouter().push).not.toHaveBeenCalled();
  });

  it("sends nothing when the person cancels", async () => {
    const fetchMock = answers([200, ALICE], [200, { sessions: [], total: 0 }]);
    render(<AccountClient />);
    await openDelete();
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "correct horse battery" } });
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Alice Example" })).toBeInTheDocument(); // still signed in
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });
});
