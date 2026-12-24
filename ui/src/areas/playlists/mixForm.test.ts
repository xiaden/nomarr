import { describe, expect, it } from "vitest";

import { EMPTY_FORM, type MixForm, mixProblem, mixRequest, parseMixParams } from "./mixForm";

const form = (patch: Partial<MixForm>): MixForm => ({ ...EMPTY_FORM, ...patch });

describe("mix form in the address", () => {
  // Spec: 20261223-055921-the-playlists-area-offers-song-path-and-song-alchemy-in-three-depths
  // Proves: A link can fill it in, and a link that says auto makes its mix once on arrival.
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
});

describe("what a mix needs", () => {
  // Spec: 20261223-055921-the-playlists-area-offers-song-path-and-song-alchemy-in-three-depths
  // Proves: The form says what is missing until it can make a mix.
  it("says what is missing for each start", () => {
    expect(mixProblem(form({}))).toBe("Pick a song to make a mix.");
    expect(mixProblem(form({ start: "path" }))).toBe("Pick a start song to make a path.");
    expect(mixProblem(form({ start: "path", song: "a" }))).toBe("Pick an end song to make a path.");
    expect(mixProblem(form({ start: "path", song: "a", end: "a" }))).toBe("Pick two different songs.");
    expect(mixProblem(form({ start: "blend" }))).toBe("Pick at least one song to add to make a mix.");
    expect(mixProblem(form({ start: "mood" }))).toBe("Pick a mood to make a mix.");
    expect(mixProblem(form({ start: "mood", mood: "sad" }))).toBeUndefined();
  });

  // Spec: 20261223-055921-the-playlists-area-offers-song-path-and-song-alchemy-in-three-depths
  // Proves: The form says what is missing until it can make a mix.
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

describe("the request a form makes", () => {
  // Spec: 20261223-055921-the-playlists-area-offers-song-path-and-song-alchemy-in-three-depths
  // Proves: A song, a mood, two songs or a blend are starts of the same form in place of separate screens, and each start makes its mix with the one API call that does it.
  it("asks the mood mix for a song kept to a mood", () => {
    expect(mixRequest(form({ song: "a", mood: "relaxed", length: "30" }))).toEqual({
      kind: "mood",
      body: { file_id: "a", mood: "relaxed", count: 30, seasonal_songs: "exclude" },
    });
  });

  // Spec: 20261223-055921-the-playlists-area-offers-song-path-and-song-alchemy-in-three-depths
  // Proves: A song, a mood, two songs or a blend are starts of the same form in place of separate screens, and each start makes its mix with the one API call that does it.
  it("asks the mood mix for a mood alone, without the song picked for another start", () => {
    expect(mixRequest(form({ start: "mood", song: "a", mood: "sad", seasonal: "include" }))).toEqual({
      kind: "mood",
      body: { mood: "sad", count: 25, seasonal_songs: "include" },
    });
  });

  // Spec: 20261223-055921-the-playlists-area-offers-song-path-and-song-alchemy-in-three-depths
  // Proves: A song, a mood, two songs or a blend are starts of the same form in place of separate screens, and each start makes its mix with the one API call that does it.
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

  // Spec: 20261223-055921-the-playlists-area-offers-song-path-and-song-alchemy-in-three-depths
  // Proves: A song, a mood, two songs or a blend are starts of the same form in place of separate screens, and each start makes its mix with the one API call that does it.
  it("sends the path's two songs, length, model and seasonal choice", () => {
    expect(mixRequest(form({ start: "path", song: "a", end: "b", model: "effnet", seasonal: "include" }))).toEqual({
      kind: "path",
      body: { start_file_id: "a", end_file_id: "b", length: 25, backbone_id: "effnet", seasonal_songs: "include" },
    });
  });
});
