import { Link, useSearchParams } from "react-router";

import {
  homeHeadline,
  NEEDS_YOU_LABEL,
  PIPELINE_OVERVIEW,
  QUICK_LINKS,
  SEE_WHAT_TO_DO,
  WELCOME_TEXT,
  WELCOME_TITLE,
} from "@/copy/pipeline";
import { cn } from "@/lib/cn";
import { useCalibration } from "@/lib/calibration";
import { formatCount } from "@/lib/format";
import { usePipeline } from "@/lib/pipeline";
import type { PipelineStep } from "@/lib/pipelineSteps";
import { Button } from "@/ui/Button";
import { Card, CardTitle } from "@/ui/Card";
import { Intro } from "@/ui/Layers";
import { Status } from "@/ui/Status";

import { LiveMap } from "./LiveMap";
import { PipelineCard, StepButton, useStepActions } from "./PipelineCard";
import { Setup } from "./Setup";

type Pipeline = ReturnType<typeof usePipeline>;

/** The dot and the one sentence that says whether Nomarr needs the person. */
function headline(pipeline: Pipeline) {
  const libraries = pipeline.libraries.data ?? [];
  if (libraries.length === 0) return { tone: "idle", title: WELCOME_TITLE, text: WELCOME_TEXT };
  if (pipeline.attention.length > 0) {
    return { tone: "alert", title: homeHeadline.needs(pipeline.attention.length), text: homeHeadline.restUpToDate };
  }
  const busy = pipeline.busyStep;
  if (busy) {
    return {
      tone: "run",
      title: busy.updatingMoods ? homeHeadline.updatingMoods : homeHeadline.working[busy.key],
      text: `${busy.text} ${homeHeadline.nothingNeedsYou}`,
    };
  }
  if (pipeline.unscanned.length > 0) {
    return {
      tone: "idle",
      title: "Ready to read your music",
      text: `${pipeline.unscanned.map((l) => l.name).join(", ")} ${pipeline.unscanned.length === 1 ? "has" : "have"} not been read yet. Press Scan now.`,
    };
  }
  if (pipeline.steps.some((step) => step.state === "waiting" && step.key !== "write")) {
    return { tone: "idle", title: homeHeadline.unfinished, text: homeHeadline.unfinishedText };
  }
  const watching = libraries.filter((library) => library.watch_mode !== "off").length;
  return {
    tone: "calm",
    title: homeHeadline.upToDate,
    text: watching > 0 ? homeHeadline.watching(watching) : homeHeadline.notWatching,
  };
}

function StatusLine({ pipeline }: { pipeline: Pipeline }) {
  const { tone, title, text } = headline(pipeline);
  return (
    <header className="flex items-start gap-3">
      <span
        aria-hidden="true"
        className={cn(
          "mt-3 size-2.5 shrink-0 rounded-full",
          tone === "calm" && "bg-calm",
          tone === "alert" && "bg-alert",
          tone === "run" && "bg-accent",
          tone === "idle" && "bg-edge",
        )}
      />
      <div>
        <h1 className="text-2xl font-semibold">{title}</h1>
        <p className="mt-1 text-muted" role="status">
          {text}
        </p>
      </div>
    </header>
  );
}

/** Steps that need the person, each with the one thing to press. */
function NeedsYou({ steps, libraries }: { steps: readonly PipelineStep[]; libraries: Pipeline["libraries"]["data"] }) {
  const [, setParams] = useSearchParams();
  const controls = useStepActions(libraries ?? []);
  return (
    <Card aria-label={NEEDS_YOU_LABEL} className="flex flex-col divide-y divide-line py-2">
      {steps.map((step) => (
        <div key={step.key} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 py-3">
          <div className="min-w-0 flex-1 basis-56">
            <p className="font-medium">{step.attention?.title}</p>
            <p className="text-sm text-muted">{step.attention?.detail}</p>
          </div>
          {step.action && step.action !== "write" && step.action !== "scan" ? (
            <StepButton action={step.action} tone="action" controls={controls} />
          ) : (
            <Button
              tone="action"
              className="min-h-11"
              onClick={() => setParams({ step: step.key }, { preventScrollReset: true })}
            >
              {SEE_WHAT_TO_DO}
            </Button>
          )}
        </div>
      ))}
      {controls.error && <Status kind="error">{controls.error.message}</Status>}
    </Card>
  );
}

function QuickLinks() {
  const link =
    "inline-flex min-h-11 items-center justify-center whitespace-nowrap rounded-lg px-3 text-sm font-medium transition-colors duration-fast ease-enter sm:px-4";
  return (
    <nav aria-label="Quick links" className="flex flex-wrap gap-2 max-sm:[&>a]:flex-auto">
      <Link to="/playlists" className={cn(link, "bg-accent text-accent-ink hover:bg-accent-hover")}>
        {QUICK_LINKS.mix}
      </Link>
      <Link to="/explore?tab=songs" className={cn(link, "bg-raised text-text hover:bg-hover")}>
        {QUICK_LINKS.find}
      </Link>
      <Link to="/curate" className={cn(link, "bg-raised text-text hover:bg-hover")}>
        {QUICK_LINKS.check}
      </Link>
    </nav>
  );
}

/**
 * Home is the pipeline: one status line, what needs the person, then the four steps with their controls,
 * beside the live library map. First run keeps the three-question setup.
 */
export function Home() {
  const pipeline = usePipeline();
  const { libraries, steps, attention } = pipeline;
  const { shipped } = useCalibration();
  const wrap = "motion-page mx-auto flex w-full max-w-7xl flex-col gap-5";

  if (libraries.isLoading)
    return (
      <div className={wrap}>
        <Status kind="loading">Loading your libraries…</Status>
      </div>
    );
  if (libraries.isError)
    return (
      <div className={wrap}>
        <Status kind="error">{libraries.error.message}</Status>
      </div>
    );

  if (libraries.data?.length === 0) {
    return (
      <div className={wrap}>
        <StatusLine pipeline={pipeline} />
        <div className="grid grid-cols-1 items-start gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
          <div className="flex flex-col gap-5">
            <Card>
              <Setup />
            </Card>
            <Card>
              <CardTitle>What happens next</CardTitle>
              <div className="text-sm leading-relaxed text-muted">{PIPELINE_OVERVIEW}</div>
            </Card>
          </div>
          <LiveMap />
        </div>
      </div>
    );
  }

  const songs = shipped.data?.songs;
  return (
    <div className={wrap}>
      <StatusLine pipeline={pipeline} />
      <Intro id="moods-compared" when={songs != null && pipeline.songReady} title="How your moods are decided">
        Nomarr compares each song with a broad collection of {formatCount(songs ?? 0)} songs, not only with your own
        music. A song tagged <i>relaxed</i> here is relaxed next to that collection. Curious how? Research shows the
        charts behind it.
      </Intro>
      {attention.length > 0 && <NeedsYou steps={attention} libraries={libraries.data} />}
      {/* Finished songs work everywhere, so these stay while the rest is still being worked on. */}
      {pipeline.songReady && <QuickLinks />}
      <div className="grid grid-cols-1 items-start gap-5 lg:grid-cols-[minmax(0,1.35fr)_minmax(0,1fr)]">
        <PipelineCard steps={steps} libraries={libraries.data ?? []} />
        <LiveMap />
      </div>
    </div>
  );
}
