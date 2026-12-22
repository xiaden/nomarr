import { AreaPage } from "@/areas/AreaPage";
import { LibraryNow } from "@/areas/pipeline/LibraryNow";
import { Setup } from "@/areas/pipeline/Setup";
import { PIPELINE_OVERVIEW } from "@/copy/pipeline";
import { formatCount } from "@/lib/format";
import { useLibraries } from "@/lib/libraries";
import { useStatus } from "@/lib/status";
import { Card, CardTitle } from "@/ui/Card";
import { Explain, Intro } from "@/ui/Layers";
import { Status } from "@/ui/Status";

import { nextStep } from "./nextStep";
import { NextStepLine } from "./NextStepLine";

export function Home() {
  const libraries = useLibraries();
  const snapshot = useStatus();
  const calibrated = snapshot?.libraries.some((entry) => entry.pipeline?.calibration_state === "calibrated") ?? false;

  if (libraries.isLoading)
    return (
      <AreaPage area="home">
        <Status kind="loading">Loading your libraries…</Status>
      </AreaPage>
    );

  if (libraries.isError)
    return (
      <AreaPage area="home">
        <Status kind="error">{libraries.error.message}</Status>
      </AreaPage>
    );

  if (libraries.data?.length === 0) {
    return (
      <AreaPage area="home" title="Welcome to Nomarr" blurb="Point it at your music and it does the rest.">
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

  const step = nextStep(libraries.data, snapshot);
  return (
    <AreaPage area="home">
      <Intro id="moods-calibrated" when={calibrated} title="Your moods are calibrated">
        Nomarr has listened to your library and tuned its mood models to your collection, so a song tagged{" "}
        <i>relaxed</i> here is relaxed compared with <i>your</i> music, not the internet's. Curious how? Research shows
        the histograms behind it.
      </Intro>
      <NextStepLine step={step} libraryCount={libraries.data?.length ?? 0} />
      {libraries.data?.map((library) => (
        <Card key={library.library_uuid}>
          <CardTitle aside={<span className="text-sm text-muted">{formatCount(library.file_count)} songs</span>}>
            {library.name}
          </CardTitle>
          <LibraryNow library={library} />
          <Explain id="home.pipeline" title="How Nomarr gets from files to tags">
            {PIPELINE_OVERVIEW}
          </Explain>
        </Card>
      ))}
    </AreaPage>
  );
}
