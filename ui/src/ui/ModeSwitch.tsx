import { Switch } from "radix-ui";

import { usePreferences } from "@/lib/preferences";

/** Global Simple/Expert switch. Simple hides power controls; nothing else. */
export function ModeSwitch() {
  const prefs = usePreferences();
  const expert = prefs.mode === "expert";
  return (
    <label className="inline-flex cursor-pointer items-center gap-2 text-sm text-muted">
      <span className={expert ? "" : "text-text"}>Simple</span>
      <Switch.Root
        checked={expert}
        onCheckedChange={(on) => prefs.setMode(on ? "expert" : "simple")}
        className="relative h-6 w-11 rounded-full bg-raised transition-colors data-[state=checked]:bg-accent"
        aria-label="Expert mode"
      >
        <Switch.Thumb className="block size-5 translate-x-0.5 rounded-full bg-text shadow transition-transform data-[state=checked]:translate-x-[22px]" />
      </Switch.Root>
      <span className={expert ? "text-text" : ""}>Expert</span>
    </label>
  );
}
