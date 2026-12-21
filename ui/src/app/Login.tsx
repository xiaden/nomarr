import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router";

import { api, unwrap } from "@/lib/api";
import { setSessionToken } from "@/lib/session";
import { Button } from "@/ui/Button";
import { NomarrMark } from "@/ui/NomarrMark";

export function Login() {
  const navigate = useNavigate();
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      const result = unwrap(await api.POST("/api/web/authentication/login", { body: { password } }));
      setSessionToken(result.session_token);
      navigate("/", { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed");
    }
  }

  return (
    <div className="flex min-h-full items-center justify-center p-6">
      <form onSubmit={submit} className="w-full max-w-sm rounded-card border border-line bg-surface p-8">
        <div className="mb-8 flex flex-col items-center gap-3 text-2xl font-semibold tracking-tight">
          <NomarrMark grooves className="size-20 text-accent" />
          Nomarr
        </div>
        <label className="mb-1 block text-sm text-muted" htmlFor="password">
          Admin password
        </label>
        <input
          id="password"
          type="password"
          autoFocus
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          className="mb-4 h-10 w-full rounded-lg border border-line bg-bg px-3 outline-none focus:border-accent"
        />
        {error && <p className="mb-4 text-sm text-alert">{error}</p>}
        <Button tone="primary" className="w-full" type="submit">
          Sign in
        </Button>
      </form>
    </div>
  );
}
