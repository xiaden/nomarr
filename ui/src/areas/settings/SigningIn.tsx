import { LogOut } from "lucide-react";
import { useState } from "react";

import { APP_COPY, PASSWORD_COPY } from "@/copy/settings";
import { signOut } from "@/lib/api";
import { Button } from "@/ui/Button";
import { Card, CardTitle } from "@/ui/Card";
import { Control } from "@/ui/Control";
import { NewPassword } from "@/ui/NewPassword";
import { Status } from "@/ui/Status";

/** Change the admin password, and sign out of this browser. */
export function SigningIn() {
  const [state, setState] = useState<"idle" | "open" | "changed">("idle");
  return (
    <Card>
      <CardTitle>Signing in</CardTitle>
      <Control id="password" title={APP_COPY.password.title} help={APP_COPY.password.help}>
        {state !== "open" && (
          <Button tone="quiet" className="min-h-11" onClick={() => setState("open")}>
            Change password
          </Button>
        )}
      </Control>
      {state === "open" && (
        <div className="max-w-sm pb-4">
          <NewPassword button={PASSWORD_COPY.save} onDone={() => setState("changed")} />
        </div>
      )}
      {state === "changed" && (
        <Status kind="done" className="mb-3">
          {PASSWORD_COPY.changed}
        </Status>
      )}
      <Control id="signOut" title={APP_COPY.signOut.title} help={APP_COPY.signOut.help}>
        <Button tone="quiet" className="min-h-11" onClick={() => void signOut()}>
          <LogOut className="size-4" />
          Sign out
        </Button>
      </Control>
    </Card>
  );
}
