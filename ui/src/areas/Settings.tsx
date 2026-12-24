import { RotateCcw } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router";

import {
  ApplyControl,
  CalibrateControl,
  PrepareSearchControl,
  ThresholdsControl,
  VramControl,
  WorkersControl,
} from "@/areas/home/controls";
import { NavidromeConnection } from "./settings/Navidrome";
import {
  ANALYSIS_FOLD,
  APP_COPY,
  DEFAULT_SECTION,
  MODES_HOW,
  SECTIONS,
  SETTINGS_ENTRIES,
  SETTINGS_NOTHING_FOUND,
  SETTINGS_SEARCH_LABEL,
  SETTINGS_SEARCH_PLACEHOLDER,
  VRAM_HOW,
  settingsFound,
  type SectionId,
} from "@/copy/settings";
import { cn } from "@/lib/cn";
import { useLibraries } from "@/lib/libraries";
import { usePreferences } from "@/lib/preferences";
import { searchSettings } from "@/lib/settingsSearch";
import { Button } from "@/ui/Button";
import { Card, CardTitle } from "@/ui/Card";
import { Control } from "@/ui/Control";
import { Select } from "@/ui/Field";
import { Advanced, Explain } from "@/ui/Layers";
import { ModeControl } from "@/ui/ModeControl";
import { SearchField } from "@/ui/SearchField";

import { AreaPage } from "./AreaPage";
import { ConfigDrafts, ConfigGroup } from "./settings/Config";
import { IndexesSection } from "./settings/Indexes";
import { LibrariesSection } from "./settings/Libraries";
import { Licences } from "./settings/Licences";
import { ApiKey, Maintenance } from "./settings/Maintenance";

function AnalysisSection() {
  const libraries = useLibraries();
  return (
    <>
      <Card>
        <CardTitle>Analysis</CardTitle>
        <WorkersControl />
        <CalibrateControl />
        <ApplyControl />
        <PrepareSearchControl libraries={libraries.data ?? []} />
        <Advanced id={ANALYSIS_FOLD} title="More controls">
          <VramControl />
          <Explain id="settings.vram">{VRAM_HOW}</Explain>
          <ThresholdsControl />
        </Advanced>
      </Card>
      <ConfigGroup id="developer" />
    </>
  );
}

function NavidromeSection() {
  return (
    <>
      <NavidromeConnection />
      <ConfigGroup id="playlist-files" />
      <ConfigGroup id="personal" />
    </>
  );
}

function ConnectionsSection() {
  return (
    <>
      <ConfigGroup id="spotify" />
      <ConfigGroup id="lidarr" />
      <ApiKey />
    </>
  );
}

function AppSection() {
  const prefs = usePreferences();
  return (
    <>
      <Card>
        <CardTitle>How Nomarr shows itself</CardTitle>
        <Control id="mode" title={APP_COPY.mode.title} help={APP_COPY.mode.help}>
          <ModeControl />
        </Control>
        <Control id="intros" title={APP_COPY.intros.title} help={APP_COPY.intros.help}>
          <Button
            tone="quiet"
            className="min-h-11"
            onClick={prefs.replayIntros}
            disabled={prefs.seen_intros.length === 0}
          >
            <RotateCcw className="size-4" />
            Replay introductions
          </Button>
        </Control>
        <Explain id="settings.modes">{MODES_HOW}</Explain>
      </Card>
      <div data-control="licences">
        <Licences />
      </div>
    </>
  );
}

const BODIES: Record<SectionId, () => React.ReactNode> = {
  libraries: () => <LibrariesSection />,
  analysis: () => <AnalysisSection />,
  navidrome: () => <NavidromeSection />,
  connections: () => <ConnectionsSection />,
  indexes: () => <IndexesSection />,
  app: () => <AppSection />,
  maintenance: () => <Maintenance />,
};

const isSection = (value: string | null): value is SectionId => SECTIONS.some((section) => section.id === value);

/** Scrolls to and marks a control once it is on the page; sections and folds mount a moment after the address changes. */
function useFocusControl(focus: string | null, section: SectionId) {
  useEffect(() => {
    if (!focus) return;
    let tries = 0;
    let marked: Element | null = null;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const find = () => {
      const element = document.querySelector(`[data-control="${CSS.escape(focus)}"]`);
      if (element) {
        marked = element;
        element.setAttribute("data-hit", "true");
        element.scrollIntoView?.({ block: "center" });
        return;
      }
      if (++tries < 20) timer = setTimeout(find, 100);
    };
    find();
    return () => {
      clearTimeout(timer);
      marked?.removeAttribute("data-hit");
    };
  }, [focus, section]);
}

export function SettingsArea() {
  const prefs = usePreferences();
  const [params, setParams] = useSearchParams();
  const requested = params.get("section");
  const section: SectionId = isSection(requested) ? requested : DEFAULT_SECTION;
  const focus = params.get("focus");
  const [query, setQuery] = useState("");
  const hits = useMemo(() => searchSettings(SETTINGS_ENTRIES, query), [query]);
  useFocusControl(focus, section);
  // A link from elsewhere can name a folded control: its fold opens once, and can be closed again by hand.
  const { setLayerOpen } = prefs;
  useEffect(() => {
    const fold = SETTINGS_ENTRIES.find((entry) => entry.section === section && entry.id === focus)?.fold;
    if (fold) setLayerOpen(`advanced:${fold}`, true);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [focus, section]);

  function open(entry: (typeof SETTINGS_ENTRIES)[number]) {
    setQuery("");
    setParams({ section: entry.section, focus: entry.id });
  }

  return (
    <AreaPage area="settings">
      <ConfigDrafts>
        <SearchField
          label={SETTINGS_SEARCH_LABEL}
          placeholder={SETTINGS_SEARCH_PLACEHOLDER}
          value={query}
          onChange={(event) => setQuery(event.target.value)}
        />
        {query.trim() ? (
          <Card>
            <p role="status" className="mb-2 text-sm text-muted">
              {hits.length === 0 ? SETTINGS_NOTHING_FOUND : settingsFound(hits.length)}
            </p>
            <ul>
              {hits.map(({ entry, sectionLabel }) => (
                <li key={`${entry.section}-${entry.id}`} className="border-t border-line first:border-t-0">
                  <button
                    type="button"
                    className="min-h-11 w-full py-2 text-left hover:text-accent"
                    onClick={() => open(entry)}
                  >
                    <span className="font-medium">{entry.title}</span>
                    <span className="ml-2 text-sm text-muted">{sectionLabel}</span>
                    <span className="block text-sm text-muted">{entry.help}</span>
                  </button>
                </li>
              ))}
            </ul>
          </Card>
        ) : (
          <>
            {/* Seven sections do not fit across a phone, and the open one could be out of sight, so there it is a select. */}
            <Select
              aria-label="Settings section"
              className="h-11 sm:hidden"
              value={section}
              onChange={(event) => setParams({ section: event.target.value })}
            >
              {SECTIONS.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.label}
                </option>
              ))}
            </Select>
            <nav aria-label="Settings sections" className="-mx-1 hidden flex-wrap gap-1 px-1 sm:flex">
              {SECTIONS.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  aria-current={item.id === section ? "page" : undefined}
                  onClick={() => setParams({ section: item.id })}
                  className={cn(
                    "min-h-11 shrink-0 rounded-lg px-3 text-sm",
                    item.id === section ? "bg-raised font-medium text-text" : "text-muted hover:text-text",
                  )}
                >
                  {item.label}
                </button>
              ))}
            </nav>
            {BODIES[section]()}
          </>
        )}
      </ConfigDrafts>
    </AreaPage>
  );
}
