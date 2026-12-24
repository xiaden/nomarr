import { describe, expect, it } from "vitest";

import { EMPTY_FORM, type MixForm, mixName, mixProblem, mixRequest, parseMixParams, writeMixParams } from "./mixForm";

const form = (patch: Partial<MixForm>): MixForm => ({ ...EMPTY_FORM, ...patch });

// Spec: 20261223-055921-the-playlists-area-offers-song-path-and-song-alchemy-in-three-depths
describe("mix form in the address", () => {
  it("reads a link that names a song and nothing else as a song start with the defaults", () => {
    const parsed = parseMixParams(new URLSearchParams("start=song&song=tok-1&auto=1"));
    expect(parsed).toMatchObject({
      start: "song",
      song: "tok-1",
      mood: "",
      length: "25",
      seasonal: "exclude",
      model: "",
    });
  });

  it("round-trips every field and leaves defaults out", () => {
    const filled = form({
      start: "blend",
      plus: ["a", "b"],
      minus: ["c"],
      mood: "sad",
      length: "40",
      seasonal: "include",
      model: "musicnn",
    });
    const written = writeMixParams(new URLSearchParams("tab=make"), filled);
    expect(parseMixParams(written)).toEqual(filled);
    expect(writeMixParams(new URLSearchParams(), EMPTY_FORM).toString()).toBe("");
    expect(written.get("tab")).toBe("make");
  });

  it("ignores values it does not know, and caps each side at 20 songs", () => {
    const parsed = parseMixParams(
      new URLSearchParams({
        start: "tempo",
        mood: "sleepy",
        seasonal: "maybe",
        plus: Array.from({ length: 30 }, (_, i) => `s${i}`).join(","),
      }),
    );
    expect(parsed).toMatchObject({ start: "song", mood: "", seasonal: "exclude" });
    expect(parsed.plus).toHaveLength(20);
  });
});

// Spec: 20261223-055921-a-song-path-or-alchemy-mix-is-refused-when-its-songs-backbone-or-length-
describe("what a mix needs", () => {
  it("says what is missing for each start", () => {
    expect(mixProblem(form({}))).toBe("Pick a song to make a mix.");
    expect(mixProblem(form({ start: "path" }))).toBe("Pick a start song to make a path.");
    expect(mixProblem(form({ start: "path", song: "a" }))).toBe("Pick an end song to make a path.");
    expect(mixProblem(form({ start: "path", song: "a", end: "a" }))).toBe("Pick two different songs.");
    expect(mixProblem(form({ start: "blend" }))).toBe("Pick at least one song to add to make a mix.");
    expect(mixProblem(form({ start: "mood" }))).toBe("Pick a mood to make a mix.");
    expect(mixProblem(form({ start: "mood", mood: "sad" }))).toBeUndefined();
  });

  it("holds the length to each start's bounds, with the path starting at 3 and a mood stopping at 100", () => {
    expect(mixProblem(form({ start: "path", song: "a", end: "b", length: "2" }))).toBe(
      "The path length must be from 3 to 200.",
    );
    expect(mixProblem(form({ start: "blend", plus: ["a"], length: "201" }))).toBe(
      "The mix length must be from 1 to 200.",
    );
    expect(mixProblem(form({ song: "a", mood: "happy", length: "101" }))).toBe(
      "A mix with a mood must be from 1 to 100.",
    );
    expect(mixProblem(form({ song: "a", mood: "happy", length: "100" }))).toBeUndefined();
  });
});

// Spec: 20261223-055921-the-playlists-area-offers-song-path-and-song-alchemy-in-three-depths
describe("the request a form makes", () => {
  it("asks the mood mix for a song kept to a mood", () => {
    expect(mixRequest(form({ song: "a", mood: "relaxed", length: "30" }))).toEqual({
      kind: "mood",
      body: { file_id: "a", mood: "relaxed", count: 30, seasonal_songs: "exclude" },
    });
  });

  // Spec: 20261223-220639-a-mood-mix-without-a-seed-song-draws-at-random-from-the-songs-whose-mood
  it("asks the mood mix for a mood alone, without the song picked for another start", () => {
    expect(mixRequest(form({ start: "mood", song: "a", mood: "sad", seasonal: "include" }))).toEqual({
      kind: "mood",
      body: { mood: "sad", count: 25, seasonal_songs: "include" },
    });
  });

  it("asks the alchemy with the song alone for a song with no mood, weight 1", () => {
    expect(mixRequest(form({ song: "a" }))).toEqual({
      kind: "alchemy",
      body: {
        add: [{ file_id: "a", weight: 1 }],
        subtract: [],
        count: 25,
        backbone_id: undefined,
        seasonal_songs: "exclude",
      },
    });
  });

  it("sends the path's two songs, length, model and seasonal choice", () => {
    expect(mixRequest(form({ start: "path", song: "a", end: "b", model: "effnet", seasonal: "include" }))).toEqual({
      kind: "path",
      body: { start_file_id: "a", end_file_id: "b", length: 25, backbone_id: "effnet", seasonal_songs: "include" },
    });
  });

  it("sends a blend's weights clamped into the range the API takes", () => {
    const request = mixRequest(form({ start: "blend", plus: ["a", "b"], minus: ["c"] }), { a: "3.5", b: "99", c: "0" });
    expect(request.kind === "alchemy" && request.body).toMatchObject({
      add: [
        { file_id: "a", weight: 3.5 },
        { file_id: "b", weight: 10 },
      ],
      subtract: [{ file_id: "c", weight: 0.1 }],
    });
  });

  it("names a list after what it was made from", () => {
    const title = (id: string) => ({ a: "Alpha", b: "Beta" })[id] ?? id;
    expect(mixName(form({ song: "a" }), title)).toBe("Like Alpha");
    expect(mixName(form({ song: "a", mood: "sad" }), title)).toBe("Like Alpha, sad");
    expect(mixName(form({ start: "path", song: "a", end: "b" }), title)).toBe("Alpha to Beta");
    expect(mixName(form({ start: "mood", mood: "happy" }), title)).toBe("Happy mix");
    expect(mixName(form({ start: "blend" }), title)).toBe("My blend");
  });
});
