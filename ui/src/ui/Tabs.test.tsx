import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, useLocation } from "react-router";
import { afterEach, describe, expect, it } from "vitest";

import { Tabs } from "./Tabs";

function Where() {
  return <output data-testid="where">{useLocation().search}</output>;
}

const tabs = (n: number) =>
  Array.from({ length: n }, (_, i) => ({ value: `t${i}`, label: `Tab ${i}`, content: <p>body {i}</p> }));

afterEach(cleanup);

describe("Tabs", () => {
  // Spec: 20261224-111054-the-open-tab-is-in-the-address
  // Proves: The tab, section or filled-in form shown on a page is part of its address, so that other pages can link to it.
  it("reads the current tab from ?tab= and writes it back when you switch", () => {
    render(
      <MemoryRouter initialEntries={["/?tab=t1"]}>
        <Tabs tabs={tabs(3)} />
        <Where />
      </MemoryRouter>,
    );
    expect(screen.getByText("body 1")).toBeTruthy();
    fireEvent.mouseDown(screen.getByRole("tab", { name: "Tab 2" }));
    expect(screen.getByText("body 2")).toBeTruthy();
    expect(screen.getByTestId("where").textContent).toBe("?tab=t2");
  });
});
