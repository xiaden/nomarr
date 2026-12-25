import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { Licences } from "./Licences";

afterEach(cleanup);

describe("Licences", () => {
  // Spec: 20261225-230653-the-vibe-model-ships-with-its-licence-and-credits
  // Proves: The model's licence and the credits for the music it was trained on ship beside it.
  it("has its own card for the text search model, with its licences and where the credits are", () => {
    render(<Licences />);
    const card = screen.getByText("Text search model").closest("div");
    expect(card?.textContent).toMatch(/vibe-embed/);
    expect(card?.textContent).toMatch(/EfficientAT \(MIT\)/);
    expect(card?.textContent).toMatch(/Qwen3-Embedding-0\.6B \(Apache-2\.0\)/);
    expect(card?.textContent).toMatch(/CREDITS\.csv/);
    expect(card?.textContent).toMatch(/Essentia licence does not cover it/);
  });
});
