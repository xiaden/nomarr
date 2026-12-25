import { useState, type FormEvent, type ReactNode } from "react";

import { PASSWORD_COPY } from "@/copy/settings";
import { api, unwrap } from "@/lib/api";
import { setSessionToken } from "@/lib/session";
import { Button } from "@/ui/Button";
import { Input, Label } from "@/ui/Field";
import { Status } from "@/ui/Status";

/**
 * Choose a new admin password. The server checks the rules and answers with a new session, so the
 * person stays signed in while every other session ends.
 */
export function NewPassword({
  current,
  button,
  onDone,
}: {
  /** The password just used to sign in; left out, the form asks for it. */
  current?: string;
  button: ReactNode;
  onDone: () => void;
}) {
  const [typedCurrent, setTypedCurrent] = useState("");
  const [password, setPassword] = useState("");
  const [repeat, setRepeat] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (password !== repeat) {
      setError(PASSWORD_COPY.different);
      return;
    }
    setError(null);
    try {
      const body = { current_password: current ?? typedCurrent, new_password: password };
      setSessionToken(unwrap(await api.POST("/api/web/authentication/password", { body })).session_token);
      setTypedCurrent("");
      setPassword("");
      setRepeat("");
      onDone();
    } catch (err) {
      setError(err instanceof Error ? err.message : PASSWORD_COPY.failed);
    }
  }

  return (
    <form onSubmit={submit} className="flex w-full flex-col gap-3">
      {current === undefined && (
        <Label text={PASSWORD_COPY.current}>
          <Input
            type="password"
            autoComplete="current-password"
            value={typedCurrent}
            onChange={(event) => setTypedCurrent(event.target.value)}
          />
        </Label>
      )}
      <Label text={PASSWORD_COPY.next}>
        <Input
          type="password"
          autoComplete="new-password"
          autoFocus={current !== undefined}
          value={password}
          onChange={(event) => setPassword(event.target.value)}
        />
      </Label>
      <Label text={PASSWORD_COPY.repeat}>
        <Input
          type="password"
          autoComplete="new-password"
          value={repeat}
          onChange={(event) => setRepeat(event.target.value)}
        />
      </Label>
      {error && (
        <Status kind="error" next={PASSWORD_COPY.unchanged}>
          {error}
        </Status>
      )}
      <Button tone="primary" type="submit" className="min-h-11" disabled={!password || !repeat}>
        {button}
      </Button>
    </form>
  );
}
