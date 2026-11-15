/**
 * System control buttons component.
 * Server restart and tag maintenance actions.
 */

import { ActionCard, Panel, SectionHeader } from "@shared/components/ui";

interface SystemControlsProps {
  onRestart: () => Promise<void>;
  onCleanNomTags?: () => Promise<void>;
  actionLoading: boolean;
}

export function SystemControls({
  onRestart,
  onCleanNomTags,
  actionLoading,
}: SystemControlsProps) {
  return (
    <Panel>
      <SectionHeader title="System Controls" />
      <ActionCard
        label="Restart Server"
        description="Stops and restarts the API server. Config changes will take effect. Page will reload automatically after restart."
        onClick={onRestart}
        disabled={actionLoading}
        variant="contained"
        color="error"
      />
      {onCleanNomTags && <ActionCard
        label="Clean nom: Tags"
        description="Remove nom: tags this Nomarr did not generate (keys left by older versions, source metadata such as ISRC) and rewrite those files' nom: tags. Mood tags are kept."
        onClick={onCleanNomTags}
        disabled={actionLoading}
        variant="outlined"
        color="warning"
      />}
    </Panel>
  );
}
