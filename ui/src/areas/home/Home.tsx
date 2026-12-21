import { ArrowRight } from "lucide-react";
import { Link } from "react-router";

import { AREAS } from "@/app/Shell";
import { AreaPage } from "@/areas/AreaPage";
import { LibraryNow } from "@/areas/pipeline/LibraryNow";
import { Setup } from "@/areas/pipeline/Setup";
import { PIPELINE_OVERVIEW } from "@/copy/pipeline";
import { useLibraries } from "@/lib/libraries";
import { useStatus } from "@/lib/status";
import { Card, CardTitle } from "@/ui/Card";
import { Explain, Intro } from "@/ui/Layers";

const DOORS = ["/explore", "/playlists", "/research"] as const;

export function Home() {
  const libraries = useLibraries();
  const snapshot = useStatus();
  const calibrated = snapshot?.libraries.some((entry) => entry.pipeline?.calibration_state === "calibrated") ?? false;

  if (libraries.isLoading)
    return (
      <AreaPage title="Home" blurb="Loading…">
        {null}
      </AreaPage>
    );

  if (libraries.data?.length === 0) {
    return (
      <AreaPage title="Welcome to Nomarr" blurb="Point it at your music and it does the rest.">
        <Card>
          <Setup />
        </Card>
        <Card>
          <CardTitle>What happens next</CardTitle>
          <div className="text-sm leading-relaxed text-muted">{PIPELINE_OVERVIEW}</div>
        </Card>
      </AreaPage>
    );
  }

  return (
    <AreaPage title="Home" blurb="What's happening, and what to do next">
      <Intro id="moods-calibrated" when={calibrated} title="Your moods are calibrated">
        Nomarr has listened to your library and tuned its mood models to your collection, so a song tagged{" "}
        <i>relaxed</i> here is relaxed compared with <i>your</i> music, not the internet's. Curious how? Research shows
        the histograms behind it.
      </Intro>
      {libraries.data?.map((library) => (
        <Card key={library.library_uuid}>
          <CardTitle
            aside={<span className="text-sm text-faint">{(library.file_count ?? 0).toLocaleString()} songs</span>}
          >
            {library.name}
          </CardTitle>
          <LibraryNow library={library} />
          <Explain id="home.pipeline" title="How Nomarr gets from files to tags">
            {PIPELINE_OVERVIEW}
          </Explain>
        </Card>
      ))}
      <div className="grid gap-3 sm:grid-cols-3">
        {DOORS.map((path) => {
          const area = AREAS.find((candidate) => candidate.path === path)!;
          const Icon = area.icon;
          return (
            <Link
              key={path}
              to={path}
              className="group rounded-card border border-line bg-surface p-4 transition-colors hover:border-accent/60"
            >
              <Icon className="mb-2 size-5 text-accent" />
              <p className="font-medium">{area.label}</p>
              <p className="text-sm text-muted">{area.blurb}</p>
              <ArrowRight className="mt-2 size-4 text-faint transition-transform group-hover:translate-x-1" />
            </Link>
          );
        })}
      </div>
    </AreaPage>
  );
}
