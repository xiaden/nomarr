import { AreaPage } from "@/areas/AreaPage";
import { NO_MUSIC_YET } from "@/copy/areas";
import { NoMusicYet, useNoMusicYet } from "@/ui/NoMusicYet";
import { Tabs } from "@/ui/Tabs";

import { ImportPlaylist } from "./Import";
import { MakeMix } from "./MakeMix";
import { SmartPlaylists } from "./Smart";

/** Make a mix is the first tab and the default, so a link from the map or a song's sheet needs no `tab` in it. */
export function Playlists() {
  const empty = useNoMusicYet();
  return (
    <AreaPage area="playlists" wide>
      <Tabs
        tabs={[
          {
            value: "make",
            label: "Make a mix",
            content: empty ? <NoMusicYet>{NO_MUSIC_YET.playlists}</NoMusicYet> : <MakeMix />,
          },
          { value: "smart", label: "Smart playlists", content: <SmartPlaylists /> },
          { value: "import", label: "Import", content: <ImportPlaylist /> },
        ]}
      />
    </AreaPage>
  );
}
