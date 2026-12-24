import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { Licences } from "./Licences";

afterEach(cleanup);

describe("Licences", () => {
  // Spec: 20261223-060106-the-vibe-model-is-packaged-by-a-pinned-hash-checked-download-at-image-bu
  // Proves: NOTICE and build_resources/models/README.md state that the model files are Apache-2.0 (EfficientAT code MIT, Qwen3-Embedding-0.6B Apache-2.0)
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
