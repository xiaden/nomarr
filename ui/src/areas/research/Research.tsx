import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useSearchParams } from "react-router";

import { AreaPage } from "@/areas/AreaPage";
import { CLEAR_RESEARCH_BODY, RESEARCH_INTRO } from "@/copy/research";
import { api } from "@/lib/api";
import { Card } from "@/ui/Card";
import { ConfirmButton } from "@/ui/Confirm";
import { Advanced } from "@/ui/Layers";
import { Tabs } from "@/ui/Tabs";

import { CalibrationTab } from "./Calibration";
import { CompareTab } from "./Compare";
import { DuelsTab } from "./Duels";
import { MoodsTab } from "./Moods";
import { InspectTab } from "./Inspect";
import { ModelsTab } from "./Models";
import { RelationsTab } from "./Relations";
import { VectorsTab } from "./Vectors";
import { Status } from "@/ui/Status";

/** Deletes every experiment's votes and history (Compare, Duels, Moods); library data is untouched. */
function ClearResearch() {
  const queryClient = useQueryClient();
  const clear = useMutation({
    mutationFn: async () => {
      // 204 has no body, so check the status rather than unwrap the data.
      const result = await api.POST("/api/web/research/clear");
      if (!result.response.ok) throw new Error(`Clearing research failed (${result.response.status})`);
    },
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["research"] }),
  });
  return (
    <div className="flex flex-wrap items-center gap-3">
      <ConfirmButton
        title="Clear all research?"
        body={CLEAR_RESEARCH_BODY}
        confirmLabel="Clear research"
        disabled={clear.isPending}
        onConfirm={() => clear.mutate()}
      >
        Clear research data
      </ConfirmButton>
      {clear.isSuccess && <p className="text-sm text-muted">Research cleared.</p>}
      {clear.error && <Status kind="error">{clear.error.message}</Status>}
    </div>
  );
}

/** Data views (the default Calibration tab and Relations) use the wide page. */
const WIDE_TABS = ["calibration", "relations"];

export function Research() {
  const [params] = useSearchParams();
  const tab = params.get("tab") ?? "calibration";
  return (
    <AreaPage area="research" wide={WIDE_TABS.includes(tab)}>
      <Card>
        <p className="text-sm text-muted">{RESEARCH_INTRO}</p>
        <Advanced id="research.clear" title="Clear research data">
          <ClearResearch />
        </Advanced>
      </Card>
      <Tabs
        tabs={[
          {
            value: "calibration",
            label: "Calibration",
            content: <CalibrationTab />,
          },
          { value: "compare", label: "Compare", content: <CompareTab /> },
          { value: "duels", label: "Duels", content: <DuelsTab /> },
          { value: "moods", label: "Moods", content: <MoodsTab /> },
          { value: "relations", label: "Relations", content: <RelationsTab /> },
          { value: "vectors", label: "Embeddings", content: <VectorsTab /> },
          { value: "models", label: "Models", content: <ModelsTab /> },
          { value: "inspect", label: "Inspect", content: <InspectTab /> },
        ]}
      />
    </AreaPage>
  );
}
