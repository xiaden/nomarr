import { AreaPage } from "@/areas/AreaPage";
import { Tabs } from "@/ui/Tabs";

import { ImportPlaylist } from "./Import";
import { MoodMix } from "./MoodMix";
import { NavidromeConnection } from "./Navidrome";
import { SmartPlaylists } from "./Smart";
import { SongAlchemy } from "./SongAlchemy";
import { SongPath } from "./SongPath";

export function Playlists() {
  return (
    <AreaPage area="playlists">
      <Tabs
        tabs={[
          { value: "smart", label: "Smart playlists", content: <SmartPlaylists /> },
          { value: "mood-mix", label: "Mood mix", content: <MoodMix /> },
          { value: "song-path", label: "Song path", content: <SongPath /> },
          { value: "song-alchemy", label: "Song alchemy", content: <SongAlchemy /> },
          { value: "import", label: "Import", content: <ImportPlaylist /> },
          { value: "navidrome", label: "Navidrome", content: <NavidromeConnection /> },
        ]}
      />
    </AreaPage>
  );
}
