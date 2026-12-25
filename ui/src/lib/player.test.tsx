import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { PlayerProvider, usePlayer } from "./player";

const links = vi.hoisted(() => ({ made: 0 }));
vi.mock("./api", () => ({
  api: { GET: async () => ({ data: { url: `/audio?sig=${++links.made}` } }) },
  unwrap: (result: { data: unknown }) => result.data,
}));

function Controls() {
  const player = usePlayer();
  return (
    <>
      <button onClick={() => player.toggle({ fileId: "a", title: "Slow Tide" })}>play</button>
      <p role="status">{player.error ?? "fine"}</p>
    </>
  );
}

let clock = 0;
let play: ReturnType<typeof vi.fn>;
beforeEach(() => {
  links.made = 0;
  clock = 1_000_000;
  vi.spyOn(performance, "now").mockImplementation(() => clock);
  play = vi.fn(async () => undefined);
  vi.spyOn(HTMLMediaElement.prototype, "play").mockImplementation(play as () => Promise<void>);
});
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

async function playing() {
  render(
    <PlayerProvider>
      <Controls />
    </PlayerProvider>,
  );
  fireEvent.click(screen.getByText("play"));
  const audio = document.querySelector("audio")!;
  await waitFor(() => expect(audio.getAttribute("src")).toBe("/audio?sig=1"));
  fireEvent.play(audio);
  return audio;
}

// Spec: 20261225-230613-the-player-goes-on-with-a-new-link-when-one-ends
// Proves: The player then goes on from the same place with a new link, as often as needed, playing or paused as it was.
it("goes on from the same place each time a link runs out", async () => {
  const audio = await playing();
  for (const [at, sig] of [
    [1200, 2],
    [2400, 3],
  ]) {
    audio.currentTime = at;
    clock += 20 * 60_000;
    fireEvent.error(audio);
    await waitFor(() => expect(audio.getAttribute("src")).toBe(`/audio?sig=${sig}`));
    expect(audio.currentTime).toBe(at);
    fireEvent.play(audio);
  }
  expect(play).toHaveBeenCalledTimes(3);

  // Paused when the link ran out: it stays paused.
  fireEvent.pause(audio);
  clock += 20 * 60_000;
  fireEvent.error(audio);
  await waitFor(() => expect(audio.getAttribute("src")).toBe("/audio?sig=4"));
  await act(async () => undefined);
  expect(play).toHaveBeenCalledTimes(3);
});

// Spec: 20261225-230613-the-player-goes-on-with-a-new-link-when-one-ends
// Proves: A new link that fails at once means the file cannot be played, and that is said.
it("says so when a fresh link fails at once", async () => {
  const audio = await playing();
  fireEvent.error(audio);
  await waitFor(() => expect(audio.getAttribute("src")).toBe("/audio?sig=2"));
  clock += 500;
  fireEvent.error(audio);
  expect(screen.getByRole("status").textContent).toMatch(/can't play this file/);
  expect(links.made).toBe(2);
});
