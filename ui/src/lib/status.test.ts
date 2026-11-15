import { describe, expect, it } from "vitest";

import { parseEvents } from "./status";

describe("parseEvents", () => {
  it("emits complete events and keeps a partial one for the next chunk", () => {
    const seen: Array<[string, string]> = [];
    const collect = (event: string, data: string) => seen.push([event, data]);

    const rest = parseEvents('event: status\ndata: {"a":1}\n\n: keepalive\n\nevent: status\ndata: {"b"', collect);
    expect(seen).toEqual([["status", '{"a":1}']]);

    parseEvents(rest + ":2}\n\n", collect);
    expect(seen).toEqual([
      ["status", '{"a":1}'],
      ["status", '{"b":2}'],
    ]);
  });
});
