import { ArrowRight, PenLine, RefreshCw } from "lucide-react";
import { Link } from "react-router";

import { useLibraryActions } from "@/lib/libraries";
import { formatCount } from "@/lib/format";
import { Button } from "@/ui/Button";
import { Status } from "@/ui/Status";

import type { NextStep } from "./nextStep";

/** Home's single suggestion: one sentence and, when there is something to press, one primary button. */
export function NextStepLine({ step, libraryCount }: { step: NextStep; libraryCount: number }) {
  const actions = useLibraryActions();
  const error = actions.scan.error ?? actions.writeTags.error;
  const named = (name: string) => (libraryCount > 1 ? ` in ${name}` : "");
  let body;
  switch (step.kind) {
    case "connecting":
      body = <Status kind="loading">Checking where your library is up to…</Status>;
      break;
    case "add":
      body = <p>Add your music folder to get started.</p>;
      break;
    case "working":
      body = <p>Nomarr is working on {step.names.join(", ")}. Nothing for you to do; progress is below.</p>;
      break;
    case "stopped":
      body = (
        <p>
          {step.names.join(", ")} {step.names.length === 1 ? "isn't" : "aren't"} finished, and nothing is running. The
          library card below says where it stopped.
        </p>
      );
      break;
    case "scan":
      body = (
        <>
          <p>
            <b>{step.library.name}</b> hasn't been read yet. A first scan reads every file; after that, Pipeline's "Scan
            for changes" only checks what changed.
          </p>
          <Button
            tone="primary"
            disabled={actions.scan.isPending}
            onClick={() => actions.scan.mutate({ library: step.library, full: true })}
          >
            <RefreshCw className="size-4" /> Scan {step.library.name}
          </Button>
        </>
      );
      break;
    case "write":
      body = (
        <>
          <p>
            Analysis is done{named(step.library.name)}. {formatCount(step.files)} file{step.files === 1 ? "" : "s"} have
            tags waiting to be written.
          </p>
          <Button
            tone="primary"
            disabled={actions.writeTags.isPending}
            onClick={() => actions.writeTags.mutate({ library: step.library })}
          >
            <PenLine className="size-4" /> Write tags
          </Button>
        </>
      );
      break;
    case "explore":
      body = (
        <>
          <p>Everything is analysed and up to date. Browse your moods or build a playlist.</p>
          {/* A link, so it navigates like one; the classes match the shared primary Button. */}
          <Link
            to="/explore"
            className="inline-flex h-10 items-center justify-center gap-2 rounded-lg bg-accent px-4 text-sm font-medium text-accent-ink transition-colors hover:bg-accent-hover"
          >
            Explore your library <ArrowRight className="size-4" />
          </Link>
        </>
      );
      break;
  }
  return (
    <section aria-label="Next step" className="rounded-card bg-surface p-5">
      <h2 className="mb-1 text-sm font-medium text-muted">Next step</h2>
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between [&>p]:text-lg">{body}</div>
      {error && (
        <Status kind="error" className="mt-3">
          {error.message}
        </Status>
      )}
    </section>
  );
}
