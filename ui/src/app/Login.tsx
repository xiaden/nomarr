import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router";

import { PASSWORD_COPY } from "@/copy/settings";
import { api, unwrap } from "@/lib/api";
import { setSessionToken } from "@/lib/session";
import { Button } from "@/ui/Button";
import { Input, Label } from "@/ui/Field";
import { NewPassword } from "@/ui/NewPassword";
import { Status } from "@/ui/Status";
import { NomarrMark } from "@/ui/NomarrMark";

export function Login() {
  const navigate = useNavigate();
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  // The password was right but is still the generated one: it only serves to choose another.
  const [choosing, setChoosing] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      const answer = await api.POST("/api/web/authentication/login", { body: { password } });
      if (answer.response.status === 409) {
        setChoosing(true);
        return;
      }
      setSessionToken(unwrap(answer).session_token);
      navigate("/", { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed");
    }
  }

  const brand = (
    <div className="mb-8 flex flex-col items-center gap-3 text-2xl font-semibold tracking-tight">
      <NomarrMark grooves className="size-20 text-accent" />
      Nomarr
    </div>
  );
  if (choosing) {
    return (
      <div className="flex min-h-full items-center justify-center p-6">
        <div className="w-full max-w-sm rounded-card bg-surface p-8">
          {brand}
          <p className="mb-4 text-sm text-muted">{PASSWORD_COPY.first}</p>
          <NewPassword
            current={password}
            button={PASSWORD_COPY.start}
            onDone={() => navigate("/", { replace: true })}
          />
        </div>
      </div>
    );
  }
  return (
    <div className="flex min-h-full items-center justify-center p-6">
      <form onSubmit={submit} className="w-full max-w-sm rounded-card bg-surface p-8">
        {brand}
        <Label text="Admin password" className="mb-4">
          <Input
            id="password"
            type="password"
            autoComplete="current-password"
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
