import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { EditSong } from "@/areas/curate/EditSong";
import { Formats } from "@/areas/curate/Formats";
import { HeadThresholds } from "@/areas/research/Thresholds";
import { ConfigDrafts, ConfigGroup } from "@/areas/settings/Config";
import { NavidromeConnection } from "@/areas/settings/Navidrome";
import { PreferencesProvider } from "@/lib/preferences";

// Each save waits until the test lets it finish, so something can be typed meanwhile.
const saves: (() => void)[] = [];
const held = () => new Promise((resolve) => saves.push(() => resolve({ data: {}, response: { ok: true } })));
const output = {
  head: "happy",
  output_index: 0,
  label: "Happy",
  is_default: true,
  cutoffs: { loose: 0.3, regular: 0.5, strict: 0.7 },
  shipped: { loose: 0.3, regular: 0.5, strict: 0.7 },
};

vi.mock("@/ui/PlayButton", () => ({ PlayButton: () => null }));
vi.mock("@/lib/api", () => ({
  api: {
    GET: async (path: string) => {
      if (path === "/api/web/preferences") return { data: { mode: "expert", seen_intros: [], open_layers: [] } };
      if (path === "/api/web/config") return { data: {} };
      if (path === "/api/web/library") return { data: { libraries: [{ library_id: "l", name: "Music" }] } };
      if (path === "/api/web/format-conversion/status") return { data: { running: false } };
      if (path === "/api/web/format-conversion/plan") return new Promise(() => {});
      if (path === "/api/web/api-key/navidrome-clients") return { data: [] };
      if (path === "/api/web/calibration/thresholds") return { data: { outputs: [{ ...output }] } };
      if (path === "/api/web/library/file/search")
        return { data: { files: [{ file_id: "f", title: "Song", artist: "Abba", album: "", path: "/m/s.mp3" }] } };
      if (path === "/api/web/library/file/{file_id}/tag")
        return {
          data: {
            path: "/m/s.mp3",
            tags: [
              { key: "title", value: "Old", is_nomarr: false },
              { key: "album", value: "Old album", is_nomarr: false },
            ],
          },
        };
      return { data: {} };
    },
    POST: () => held(),
    PATCH: () => held(),
    PUT: () => held(),
  },
  unwrap: (result: { data: unknown }) => result.data,
}));

afterEach(() => {
  cleanup();
  saves.length = 0;
});

function mount(node: ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <PreferencesProvider>{node}</PreferencesProvider>
    </QueryClientProvider>,
  );
}

const type = (field: HTMLElement, value: string) => fireEvent.change(field, { target: { value } });
const shown = (field: HTMLElement) => (field as HTMLInputElement).value;

/** Lets every save finish, those started by finishing an earlier one too. */
async function finish(count: number) {
  for (let done = 0; done < count; done++) {
    await waitFor(() => expect(saves.length).toBeGreaterThan(done));
    saves[done]!();
  }
}

/** Saves two fields, types in the first again while the save runs, and checks what is left. */
async function typedDuringSave(first: () => Promise<HTMLElement>, second: () => HTMLElement, save: () => void) {
  const field = await first();
  type(field, "0.21");
  type(second(), "0.41");
  save();
  await waitFor(() => expect(saves.length).toBe(1));
  type(field, "0.22");
  await finish(2);
  await waitFor(() => expect(shown(second())).not.toBe("0.41"));
  expect(shown(field)).toBe("0.22");
}

const click = (name: RegExp | string) => () => fireEvent.click(screen.getByRole("button", { name }));

describe("Forms keep what is typed while a save runs", () => {
  // Spec: 20261222-034755-stored-configuration-holds-only-known-valid-keys-and-the-web-sees-and-ch
  // Proves: Startup seeds missing keys and keeps what the admin changed
  it("on the Settings page", async () => {
    mount(
      <ConfigDrafts>
        <ConfigGroup id="spotify" />
      </ConfigDrafts>,
    );
    await typedDuringSave(
      () => screen.findByLabelText("Spotify client ID"),
      () => screen.getByLabelText("Spotify client secret"),
      click(/^Save 2/),
    );
    expect(screen.queryByText("Saved.")).toBeNull();
    expect(screen.getByRole("button", { name: "Save 1 change" })).toBeTruthy();
  });

  // Spec: 20261222-034755-stored-configuration-holds-only-known-valid-keys-and-the-web-sees-and-ch
  // Proves: Startup seeds missing keys and keeps what the admin changed
  it("on the Navidrome connection", async () => {
    mount(<NavidromeConnection />);
    await typedDuringSave(
      async () => screen.getByLabelText("Navidrome address"),
      () => screen.getByLabelText("API key"),
      click("Save"),
    );
  });

  // Spec: 20261222-034755-stored-configuration-holds-only-known-valid-keys-and-the-web-sees-and-ch
  // Proves: Startup seeds missing keys and keeps what the admin changed
  it("in the conversion settings", async () => {
    mount(<Formats />);
    await typedDuringSave(
      () => screen.findByLabelText("Files at a time"),
      () => screen.getByLabelText("Bitrate (kbps)"),
      click("Save"),
    );
  });

  // Spec: 20261222-034755-a-song-keeps-one-coherent-set-of-tags-and-derived-data-through-scans-edi
  // Proves: each song holds one consistent set of tags and derived data
  it("in the song editor", async () => {
    mount(<EditSong />);
    type(screen.getByLabelText("Find a song to edit"), "song");
    fireEvent.click(await screen.findByRole("button", { name: /Song/ }));
    await typedDuringSave(
      () => screen.findByLabelText("title"),
      () => screen.getByLabelText("album"),
      click("Save"),
    );
  });

  // Spec: 20261222-034755-stored-configuration-holds-only-known-valid-keys-and-the-web-sees-and-ch
  // Proves: Startup seeds missing keys and keeps what the admin changed
  it("in the mood cut-offs", async () => {
    mount(<HeadThresholds />);
    fireEvent.click(await screen.findByRole("button", { name: /Happy/ }));
    const loose = screen.getByLabelText("Loose from");
    type(loose, "0.21");
    fireEvent.click(screen.getByRole("button", { name: "Save and re-apply" }));
    fireEvent.click(screen.getByRole("button", { name: "Save and re-apply" }));
    await waitFor(() => expect(saves.length).toBe(1));
    type(loose, "0.22");
    // The server now reports the saved value.
    output.cutoffs = { ...output.cutoffs, loose: 0.21 };
    await finish(1);
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(shown(screen.getByLabelText("Loose from"))).toBe("0.22");
  });
});
