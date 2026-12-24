import type { ReactNode } from "react";
import { Link } from "react-router";

import { ADD_LIBRARY_NOTE, STAGE_EXPLAINERS, STEP_WHY } from "@/copy/pipeline";
import type { Library } from "@/lib/libraries";
import type { PipelineStep, StepKey } from "@/lib/pipelineSteps";
import { Control, ControlGroupTitle } from "@/ui/Control";
import { Advanced, Explain } from "@/ui/Layers";

import {
  ApplyControl,
  AuthorityControl,
  AutoWriteControl,
  CalibrateControl,
  FullRescanControl,
  PrepareSearchControl,
  RepairTagsControl,
  ScanControl,
  ThresholdsControl,
  VramControl,
  WatchControl,
  WorkersControl,
  WriteModeControl,
  WriteNowControl,
} from "./controls";

/** Per library when there are several: a name above each library's controls. */
function EachLibrary({
  libraries,
  children,
}: {
  libraries: readonly Library[];
  children: (library: Library) => ReactNode;
}) {
  return (
    <>
      {libraries.map((library) => (
        <div key={library.library_uuid}>
          {libraries.length > 1 && <ControlGroupTitle name={library.name} detail={library.root_path} />}
          {children(library)}
        </div>
      ))}
    </>
  );
}

/** The controls of one step, opened from Home's pipeline card. */
export function StepPanel({ step, libraries }: { step: PipelineStep; libraries: readonly Library[] }) {
  const key: StepKey = step.key;
  return (
    <div className="rounded-lg bg-bg px-4 py-2">
      <p className="py-2 text-sm text-muted">{STEP_WHY[key]}</p>
      {key === "scan" && (
        <>
          <EachLibrary libraries={libraries}>
            {(library) => (
              <>
                <ScanControl library={library} />
                <WatchControl library={library} />
                <Advanced id="home.scan" title="More controls">
                  <FullRescanControl library={library} />
                  <RepairTagsControl library={library} />
                </Advanced>
              </>
            )}
          </EachLibrary>
          <p className="py-2 text-sm text-muted">
            {ADD_LIBRARY_NOTE}{" "}
            <Link to="/settings?section=libraries" className="text-accent underline underline-offset-2">
              Settings
            </Link>
            .
          </p>
        </>
      )}
      {key === "analyse" && (
        <>
          <WorkersControl />
          <Advanced id="home.analyse" title="More controls">
            <VramControl />
          </Advanced>
        </>
      )}
      {key === "calibrate" && (
        <>
          <CalibrateControl />
          <ApplyControl />
          <Advanced id="home.calibrate" title="More controls">
            <ThresholdsControl />
          </Advanced>
        </>
      )}
      {key === "write" && (
        <>
          {step.state === "warn" && step.attention && (
            <Control id="writeFailed" title={step.attention.title} help={step.attention.detail} />
          )}
          <WriteNowControl />
          <EachLibrary libraries={libraries}>
            {(library) => (
              <>
                <WriteModeControl library={library} />
                <AutoWriteControl library={library} />
              </>
            )}
          </EachLibrary>
          <Advanced id="home.write" title="More controls">
            <AuthorityControl />
          </Advanced>
        </>
      )}
      {key === "search" && <PrepareSearchControl libraries={libraries} />}
      <Explain id={`home.step.${key}`}>{STAGE_EXPLAINERS[key]}</Explain>
      <div className="h-2" />
    </div>
  );
}
