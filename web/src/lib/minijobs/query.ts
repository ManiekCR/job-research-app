// URL params of /minijobs: parsing and link building. Pure, so Vitest can test it.

export const WHERE = ["near", "remote", "unknown"] as const;
export const MAX_KM = [2, 4, 6, 8] as const;
export const VIEWS = ["open", "new", "saved", "applied", "dismissed"] as const;
export const PAGE_SIZE = 30;

export type MinijobsQuery = {
  q: string;
  type: string;
  where: (typeof WHERE)[number] | null;
  km: number | null;
  view: (typeof VIEWS)[number];
  sort: "recent" | "distance";
  page: number;
};

type RawParams = Record<string, string | string[] | undefined>;

export function parseMinijobsQuery(sp: RawParams): MinijobsQuery {
  const get = (key: string) => {
    const value = sp[key];
    return (Array.isArray(value) ? value[0] : value) ?? "";
  };
  const where = get("where") as (typeof WHERE)[number];
  const view = get("view") as (typeof VIEWS)[number];
  const km = Number(get("km"));
  const page = Number(get("page"));

  return {
    q: get("q").trim(),
    type: get("type"),
    where: WHERE.includes(where) ? where : null,
    km: (MAX_KM as readonly number[]).includes(km) ? km : null,
    view: VIEWS.includes(view) ? view : "open",
    sort: get("sort") === "distance" ? "distance" : "recent",
    page: Number.isInteger(page) && page >= 1 ? page : 1,
  };
}

export function buildMinijobsHref(query: MinijobsQuery, patch: Partial<MinijobsQuery> = {}): string {
  const next = { ...query, ...patch };
  const params = new URLSearchParams();
  if (next.q) params.set("q", next.q);
  if (next.type) params.set("type", next.type);
  if (next.where) params.set("where", next.where);
  if (next.km !== null) params.set("km", String(next.km));
  if (next.view !== "open") params.set("view", next.view);
  if (next.sort !== "recent") params.set("sort", next.sort);
  if (next.page > 1) params.set("page", String(next.page));
  const qs = params.toString();
  return qs ? `/minijobs?${qs}` : "/minijobs";
}
