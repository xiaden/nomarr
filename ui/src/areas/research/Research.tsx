import { AreaPage } from "@/areas/AreaPage";
import { RESEARCH_INTRO } from "@/copy/research";
import { Card } from "@/ui/Card";
import { Tabs } from "@/ui/Tabs";

import { CalibrationTab } from "./Calibration";
import { CompareTab } from "./Compare";
import { DuelsTab } from "./Duels";
import { MoodsTab } from "./Moods";
import { InspectTab } from "./Inspect";
import { ModelsTab } from "./Models";
import { RelationsTab } from "./Relations";
import { VectorsTab } from "./Vectors";

export function Research() {
  return (
    <AreaPage title="Research" blurb="Look under the hood">
      <Card>
        <p className="text-sm text-muted">{RESEARCH_INTRO}</p>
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
