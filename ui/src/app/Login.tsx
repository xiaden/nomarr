import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router";

import { api, unwrap } from "@/lib/api";
import { setSessionToken } from "@/lib/session";
import { Button } from "@/ui/Button";
import { Input, Label } from "@/ui/Field";
import { Status } from "@/ui/Status";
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
      <form onSubmit={submit} className="w-full max-w-sm rounded-card bg-surface p-8">
        <div className="mb-8 flex flex-col items-center gap-3 text-2xl font-semibold tracking-tight">
          <NomarrMark grooves className="size-20 text-accent" />
          Nomarr
        </div>
        <Label text="Admin password" className="mb-4">
          <Input
            id="password"
            type="password"
            autoFocus
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
        </Label>
        {error && (
          <Status kind="error" className="mb-4">
            {error}
          </Status>
        )}
        <Button tone="primary" className="w-full" type="submit">
          Sign in
        </Button>
      </form>
    </div>
  );
}
