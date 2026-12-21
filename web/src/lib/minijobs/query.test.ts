import { describe, expect, it } from "vitest";
import { buildMinijobsHref, parseMinijobsQuery } from "./query";

describe("parseMinijobsQuery", () => {
  it("falls back to the defaults on missing or invalid values", () => {
    expect(parseMinijobsQuery({ where: "moon", km: "3", view: "x", page: "-1" })).toEqual({
      q: "", type: "", where: null, km: null, view: "open", sort: "recent", page: 1,
    });
  });

  it("round-trips through buildMinijobsHref", () => {
    const query = parseMinijobsQuery({ type: "Büro und Sekretariat", km: "4", view: "saved", page: "2" });
    const params = Object.fromEntries(new URL(buildMinijobsHref(query), "http://x").searchParams);
    expect(parseMinijobsQuery(params)).toEqual(query);
  });

  it("omits defaults from the URL", () => {
    expect(buildMinijobsHref(parseMinijobsQuery({}))).toBe("/minijobs");
  });
});
