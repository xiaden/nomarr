import { AreaPage } from "@/areas/AreaPage";
import { Tabs } from "@/ui/Tabs";

import { ImportPlaylist } from "./Import";
import { MoodMix } from "./MoodMix";
import { NavidromeConnection } from "./Navidrome";
import { SmartPlaylists } from "./Smart";

export function Playlists() {
  return (
    <AreaPage title="Playlists" blurb="Smart playlists from your tags, imports, and Navidrome">
      <Tabs
        tabs={[
          { value: "smart", label: "Smart playlists", content: <SmartPlaylists /> },
          { value: "mood-mix", label: "Mood mix", content: <MoodMix /> },
          { value: "import", label: "Import", content: <ImportPlaylist /> },
          { value: "navidrome", label: "Navidrome", content: <NavidromeConnection /> },
        ]}
      />
    </AreaPage>
  );
}
