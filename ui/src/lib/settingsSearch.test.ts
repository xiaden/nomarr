import { describe, expect, it } from "vitest";

import { SECTIONS, SETTINGS_ENTRIES } from "@/copy/settings";
import { CONTROLS } from "@/copy/pipeline";

import { searchSettings } from "./settingsSearch";

const ids = (query: string) => searchSettings(SETTINGS_ENTRIES, query).map((hit) => hit.entry.id);

describe("settings search", () => {
  // Spec: 20261223-224409-settings-has-one-address-for-each-section-and-a-search-that-finds-every-
  // Proves: It finds a control by its section, title, help text, button text or the everyday words listed for it (graphics card for the number of songs analysed at once);
  it("finds a control by its title, its help and its button text", () => {
    expect(ids("full rescan")).toContain("rescan");
    expect(ids("reads every file")).toContain("rescan");
    expect(ids("rebuild")).toContain("index-map");
    expect(ids("restart")).toContain("restart");
  });

  // Spec: 20261223-224409-settings-has-one-address-for-each-section-and-a-search-that-finds-every-
  // Proves: It finds a control by its section, title, help text, button text or the everyday words listed for it (graphics card for the number of songs analysed at once);
  it("finds every control of a section by the section's name", () => {
    const libraries = SETTINGS_ENTRIES.filter((entry) => entry.section === "libraries").map((entry) => entry.id);
    expect(libraries.length).toBeGreaterThan(5);
    for (const id of libraries) expect(ids("libraries")).toContain(id);
  });

  // Spec: 20261223-224409-settings-has-one-address-for-each-section-and-a-search-that-finds-every-
  // Proves: It finds a control by its section, title, help text, button text or the everyday words listed for it (graphics card for the number of songs analysed at once);
  it("finds a control by the word a person would type for it", () => {
    expect(ids("calibrate")).toEqual(expect.arrayContaining(["calibrate", "apply"]));
    expect(ids("graphics card")).toContain("workers");
    expect(ids("GPU")).toContain("workers");
  });

  // Spec: 20261223-224409-settings-has-one-address-for-each-section-and-a-search-that-finds-every-
  // Proves: every word must match, in any order.
  it("needs every word, in any order, and finds nothing for an empty search", () => {
    expect(ids("rescan full")).toContain("rescan");
    expect(ids("full banana")).toEqual([]);
    expect(ids("   ")).toEqual([]);
  });

  // Spec: 20261223-224229-each-area-of-the-ui-has-one-job-and-home-runs-the-whole-pipeline
  // Proves: A control that helps in two places may appear in both, as the same component with the same words.
  it("has every shared control that Settings shows, from the same words Home shows", () => {
    const homeOnly = new Set(["writeNow", "authority"]);
    for (const id of Object.keys(CONTROLS)) {
      if (homeOnly.has(id)) continue;
      const entry = SETTINGS_ENTRIES.find((candidate) => candidate.id === id);
      expect(entry, id).toBeTruthy();
      expect(entry?.title).toBe(CONTROLS[id as keyof typeof CONTROLS].title);
    }
  });

  // Spec: 20261224-111054-the-open-tab-is-in-the-address
  // Proves: The tab, section or filled-in form shown on a page is part of its address, so that other pages can link to it.
  it("keeps the section ids other areas link to", () => {
    expect(SECTIONS.map((section) => section.id)).toEqual(
      expect.arrayContaining(["libraries", "indexes", "navidrome"]),
    );
  });
});
