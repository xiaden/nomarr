import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { signOut } from "@/lib/api";
import { getSessionToken, setSessionToken } from "@/lib/session";

import { Login } from "./Login";

/** The server, behind the generated client: answers a POST by path and body. */
const server = vi.hoisted(() => vi.fn());
vi.mock("openapi-fetch", () => ({
  default: () => ({
    use: () => undefined,
    POST: async (path: string, options?: { body?: unknown }) => server(path, options?.body),
  }),
}));
const ok = (data: unknown) => ({ data, response: { status: 200 } });
const assign = vi.fn();

beforeEach(() => vi.stubGlobal("location", { ...window.location, assign }));
afterEach(() => {
  cleanup();
  localStorage.clear();
  vi.unstubAllGlobals();
  server.mockReset();
  assign.mockReset();
});

const type = (label: string, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } });

describe("Signing in and out", () => {
  // Spec: 20261225-080822-the-password-nomarr-generates-only-serves-to-choose-another-one
  // Proves: It signs no one in: with it a person can only choose their own password.
  it("asks for a new password when the generated one is used, and signs in with that", async () => {
    server.mockImplementation((path: string, body: unknown) => {
      if (path.endsWith("/login")) return { error: { detail: "Choose one first" }, response: { status: 409 } };
      expect(body).toEqual({ current_password: "made-by-nomarr", new_password: "blue tram sings" });
      return ok({ session_token: "fresh", expires_in: 86400 });
    });
    render(
      <MemoryRouter initialEntries={["/login"]}>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route path="/" element={<p>Home</p>} />
        </Routes>
      </MemoryRouter>,
    );
    type("Admin password", "made-by-nomarr");
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    await screen.findByLabelText("New password");
    expect(getSessionToken()).toBeNull();

    type("New password", "blue tram sings");
    type("New password again", "blue tram sings");
    fireEvent.click(screen.getByRole("button", { name: "Save and sign in" }));
    await screen.findByText("Home");
    expect(getSessionToken()).toBe("fresh");
  });

  // Spec: 20261225-080632-a-person-can-change-the-password-and-sign-out-in-the-web-interface
  // Proves: Signing out ends the session on the server and forgets it in this browser, also when Nomarr cannot be reached at that moment.
  it.each([
    ["the server answers", () => ok({ status: "logged_out" })],
    [
      "the server is down",
      () => {
        throw new TypeError("Failed to fetch");
      },
    ],
  ])("forgets the session when %s", async (_when, answer) => {
    setSessionToken("mine");
    server.mockImplementation(answer);
    await signOut();
    expect(server).toHaveBeenCalledWith("/api/web/authentication/logout", undefined);
    expect(getSessionToken()).toBeNull();
    expect(assign).toHaveBeenCalledWith("/login");
  });
});
