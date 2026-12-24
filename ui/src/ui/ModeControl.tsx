import { usePreferences } from "@/lib/preferences";

import { Segmented } from "./Segmented";

/** Simple or Expert for the whole app. The top bar and Settings both show this one component. */
export function ModeControl({ className }: { className?: string }) {
  const prefs = usePreferences();
  return (
    <Segmented
      label="Mode"
      value={prefs.mode}
      options={["simple", "expert"] as const}
      labels={{ simple: "Simple", expert: "Expert" }}
      onChange={prefs.setMode}
      className={className}
    />
  );
}
