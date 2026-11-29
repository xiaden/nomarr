import { RotateCcw } from "lucide-react";

import { usePreferences } from "@/lib/preferences";
import { Button } from "@/ui/Button";
import { Card, CardTitle } from "@/ui/Card";
import { Explain } from "@/ui/Layers";

import { AreaPage } from "./AreaPage";
import { ConfigGroups } from "./settings/Config";
import { Licences } from "./settings/Licences";
import { ApiKey, Maintenance } from "./settings/Maintenance";

export function SettingsArea() {
  const prefs = usePreferences();
  return (
    <AreaPage title="Settings" blurb="Configuration and maintenance">
      <Card>
        <CardTitle>How Nomarr shows itself</CardTitle>
        <p className="text-sm text-muted">
          You are in <span className="text-text">{prefs.mode === "expert" ? "Expert" : "Simple"}</span> mode. Use the
          switch in the header to change it.
        </p>
        <Explain id="settings.modes">
          Simple mode hides power tools such as thresholds, index rebuilds and raw scores, so the everyday controls stay
          uncluttered. Expert mode shows them. Pin an Advanced section to keep it visible in Simple mode. Every area is
          reachable in both modes.
        </Explain>
        <div className="mt-4">
          <Button tone="quiet" onClick={prefs.replayIntros} disabled={prefs.seen_intros.length === 0}>
            <RotateCcw className="size-4" />
            Replay introductions
          </Button>
        </div>
      </Card>
      <ConfigGroups />
      <ApiKey />
      <Maintenance />
      <Licences />
    </AreaPage>
  );
}
