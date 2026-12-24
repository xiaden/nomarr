import { ChevronLeft, ChevronRight } from "lucide-react";
import { Link, useSearchParams } from "react-router";

import { AreaPage } from "@/areas/AreaPage";
import { CLEAR_RESEARCH_NOTE, RESEARCH_GROUPS } from "@/copy/research";
import { usePreferences } from "@/lib/preferences";
import { Card, CardTitle } from "@/ui/Card";

import { CalibrationTab } from "./Calibration";
import { CompareTab } from "./Compare";
import { DuelsTab } from "./Duels";
import { InspectTab } from "./Inspect";
import { ModelsTab } from "./Models";
import { MoodsTab } from "./Moods";
import { HeadThresholds } from "./Thresholds";

const PAGES: Record<string, () => React.ReactNode> = {
  compare: () => <CompareTab />,
  duels: () => <DuelsTab />,
  moods: () => <MoodsTab />,
  calibration: () => <CalibrationTab />,
  thresholds: () => <HeadThresholds />,
  models: () => <ModelsTab />,
  inspect: () => <InspectTab />,
};

/** The chart pages use the wide layout. */
const WIDE = ["calibration"];

/** Experiments and model work only. Rebuilds and clearing live in Settings, Measure again and Apply on Home. */
export function Research() {
  const [params] = useSearchParams();
  const prefs = usePreferences();
  const tab = params.get("tab") ?? "";
  const page = PAGES[tab];
  const title = RESEARCH_GROUPS.flatMap((group) => group.rows).find((row) => row.tab === tab)?.title;
  return (
    <AreaPage area="research" wide={WIDE.includes(tab)}>
      {page ? (
        <>
          <nav aria-label="Research">
            <Link to="/research" className="inline-flex min-h-11 items-center gap-1 text-sm text-muted hover:text-text">
              <ChevronLeft className="size-4" /> Research
            </Link>
            {title && <h2 className="text-lg font-semibold">{title}</h2>}
          </nav>
          {page()}
        </>
      ) : (
        <>
          <div className="grid gap-5 md:grid-cols-2">
            {RESEARCH_GROUPS.map((group) => (
              <Card key={group.title}>
                <CardTitle>{group.title}</CardTitle>
                <ul>
                  {group.rows
                    .filter((row) => !row.expert || prefs.mode === "expert")
                    .map((row) => (
                      <li key={row.tab} className="border-t border-line first:border-t-0">
                        <Link
                          to={`/research?tab=${row.tab}`}
                          className="flex min-h-11 items-center justify-between gap-3 py-3 hover:text-accent"
                        >
                          <span>
                            <span className="block font-medium">{row.title}</span>
                            <span className="block text-sm text-muted">{row.help}</span>
                          </span>
                          <ChevronRight className="size-4 shrink-0 text-faint" />
                        </Link>
                      </li>
                    ))}
                </ul>
              </Card>
            ))}
          </div>
          <p className="text-sm text-muted">
            {CLEAR_RESEARCH_NOTE}{" "}
            <Link to="/settings?section=maintenance&focus=research" className="text-accent hover:underline">
              Settings
            </Link>
            .
          </p>
        </>
      )}
    </AreaPage>
  );
}
