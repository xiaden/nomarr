import { SONG_MIX_SEASONAL_HELP, SONG_MIX_SEASONAL_LABEL } from "@/copy/playlists";
import type { SeasonalChoice as Choice } from "@/lib/songMix";
import { Label, Select } from "@/ui/Field";

/** Whether songs confirmed as seasonal may appear in a made mix. One wording and one default ("exclude") everywhere. */
export function SeasonalChoice({ value, onChange }: { value: Choice; onChange: (value: Choice) => void }) {
  return (
    <>
      <Label text={SONG_MIX_SEASONAL_LABEL}>
        <Select className="w-48" value={value} onChange={(event) => onChange(event.target.value as Choice)}>
          <option value="exclude">Leave them out</option>
          <option value="include">Include them</option>
        </Select>
      </Label>
      <p className="mt-2 basis-full text-sm text-muted">{SONG_MIX_SEASONAL_HELP}</p>
    </>
  );
}
