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

  it("offers a select for the phone only when there are more than four tabs", () => {
    const { unmount } = render(
      <MemoryRouter>
        <Tabs tabs={tabs(4)} />
      </MemoryRouter>,
    );
    expect(screen.queryByRole("combobox", { name: "Section" })).toBeNull();
    unmount();
    render(
      <MemoryRouter>
        <Tabs tabs={tabs(5)} />
      </MemoryRouter>,
    );
    expect(screen.getByRole("combobox", { name: "Section" })).toBeTruthy();
  });

  it("the tab panel is not a keyboard tab stop", () => {
    render(
      <MemoryRouter>
        <Tabs tabs={tabs(2)} />
      </MemoryRouter>,
    );
    expect(screen.getByRole("tabpanel").getAttribute("tabindex")).toBe("-1");
  });
});
