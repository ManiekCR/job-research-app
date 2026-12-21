import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";
import { Icon } from "@/components/icons";
import { PublishedDate } from "@/components/published-date";
import { createClient } from "@/lib/supabase/server";
import { escapeForPostgrestOr } from "@/lib/jobs/search-params";
import {
  buildMinijobsHref,
  parseMinijobsQuery,
  MAX_KM,
  PAGE_SIZE,
} from "@/lib/minijobs/query";
import { setMinijobStatus } from "./actions";
import { SearchButton } from "./search-button";

export const metadata: Metadata = { title: "Minijobs" };

// A "new" Minijob the searches haven't returned for this long is probably gone.
const STALE_AFTER_MS = 14 * 86_400_000;

type Row = {
  id: string;
  title: string;
  company_name: string | null;
  category: string | null;
  occupation: string | null;
  location: string | null;
  distance_km: number | null;
  is_remote: boolean;
  url: string;
  hourly_pay_min: number | null;
  hourly_pay_max: number | null;
  posted_at: string | null;
  status: "new" | "saved" | "applied" | "dismissed";
  sources_seen: string[];
};

function pay(row: Row): string | null {
  const { hourly_pay_min: min, hourly_pay_max: max } = row;
  if (min === null && max === null) return null;
  const range = min !== null && max !== null && min !== max ? `${min}–${max}` : `${min ?? max}`;
  return `€${range}/h`;
}

function Select({ name, label, value, children }: {
  name: string;
  label: string;
  value: string | number;
  children: React.ReactNode;
}) {
  return (
    <span className="select">
      <select name={name} defaultValue={value} aria-label={label} className="field !h-8 !text-[13px]">
        {children}
      </select>
      <Icon name="chevronDown" />
    </span>
  );
}

export default async function MinijobsPage({
  searchParams,
}: {
  searchParams: Promise<{ [key: string]: string | string[] | undefined }>;
}) {
  const query = parseMinijobsQuery(await searchParams);
  const supabase = await createClient();
  const {
    data: { user },
  } = await supabase.auth.getUser();
  const userId = user!.id;

  // Types of work present in the data, for the filter. Read in pages of 1000 (PostgREST's cap).
  const types = new Set<string>();
  for (let from = 0; ; from += 1000) {
    const { data, error } = await supabase
      .from("minijobs")
      .select("category")
      .eq("user_id", userId)
      .order("id")
      .range(from, from + 999);
    if (error) throw new Error(error.message);
    for (const row of data) if (row.category) types.add(row.category);
    if (data.length < 1000) break;
  }

  const { data: lastRun } = await supabase
    .from("minijob_runs")
    .select("started_at")
    .eq("user_id", userId)
    .eq("status", "done")
    .order("started_at", { ascending: false })
    .limit(1)
    .maybeSingle();

  let request = supabase
    .from("minijobs")
    .select(
      "id, title, company_name, category, occupation, location, distance_km, is_remote, url, hourly_pay_min, hourly_pay_max, posted_at, status, sources_seen",
      { count: "exact" },
    )
    .eq("user_id", userId);

  if (query.view === "open") request = request.neq("status", "dismissed");
  else request = request.eq("status", query.view);
  if (lastRun) {
    const cutoff = new Date(Date.parse(lastRun.started_at) - STALE_AFTER_MS).toISOString();
    request = request.or(`status.neq.new,last_seen_at.gte.${cutoff}`);
  }
  const q = escapeForPostgrestOr(query.q);
  if (q) request = request.or(`title.ilike.%${q}%,company_name.ilike.%${q}%`);
  if (query.type) request = request.eq("category", query.type);
  if (query.where === "near") request = request.eq("is_remote", false).not("distance_km", "is", null);
  if (query.where === "remote") request = request.eq("is_remote", true);
  if (query.where === "unknown") request = request.eq("is_remote", false).is("distance_km", null);
  if (query.km !== null) request = request.lte("distance_km", query.km);
  if (query.sort === "distance") {
    request = request.order("distance_km", { ascending: true, nullsFirst: false });
  }

  const from = (query.page - 1) * PAGE_SIZE;
  const { data, error, count } = await request
    .order("posted_at", { ascending: false, nullsFirst: false })
    .order("id")
    .range(from, from + PAGE_SIZE - 1);

  // A page past the end (e.g. after dismissing the last row on it) goes back to the start.
  if (error?.code === "PGRST103") redirect(buildMinijobsHref(query, { page: 1 }));

  const rows = (data ?? []) as Row[];
  const total = count ?? 0;
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const filtered = buildMinijobsHref(query, { page: 1, sort: "recent" }) !== "/minijobs";

  return (
    <main className="mx-auto flex w-full max-w-[1200px] flex-col gap-4 p-4 md:gap-5 md:px-10 md:pb-10 md:pt-8">
      <header className="flex flex-wrap items-end justify-between gap-x-6 gap-y-3">
        <div className="flex flex-col gap-1">
          <h1 className="page-title">Minijobs</h1>
          <span className="text-[13px] text-text-3">
            <span className="font-num text-text-2">{total}</span> within 8 km of Dahlem / Steglitz or remote
          </span>
        </div>
        <SearchButton />
      </header>

      {/* The key makes the fields reset when the URL changes (e.g. "Clear filters"). */}
      <form
        key={buildMinijobsHref(query, { page: 1 })}
        method="get"
        action="/minijobs"
        role="search"
        className="card flex flex-wrap items-center gap-2 p-3.5"
      >
        <input
          type="search"
          name="q"
          defaultValue={query.q}
          placeholder="Search title or company"
          aria-label="Search title or company"
          className="field min-w-48 flex-1"
        />
        <Select name="type" label="Type of work" value={query.type}>
          <option value="">All types of work</option>
          {[...types].sort().map((type) => (
            <option key={type} value={type}>{type}</option>
          ))}
        </Select>
        <Select name="where" label="Where" value={query.where ?? ""}>
          <option value="">Anywhere</option>
          <option value="near">Near me</option>
          <option value="remote">Remote</option>
          <option value="unknown">Distance unknown</option>
        </Select>
        <Select name="km" label="Maximum distance" value={query.km ?? ""}>
          <option value="">Any distance</option>
          {MAX_KM.map((km) => (
            <option key={km} value={km}>Up to {km} km</option>
          ))}
        </Select>
        <Select name="view" label="Status" value={query.view}>
          <option value="open">All but dismissed</option>
          <option value="new">New</option>
          <option value="saved">Saved</option>
          <option value="applied">Applied</option>
          <option value="dismissed">Dismissed</option>
        </Select>
        <Select name="sort" label="Sort by" value={query.sort}>
          <option value="recent">Sort: most recent</option>
          <option value="distance">Sort: nearest</option>
        </Select>
        <div className="ml-auto flex items-center gap-3">
          {filtered && (
            <Link href="/minijobs" className="text-[13px] font-medium">
              Clear filters
            </Link>
          )}
          <button type="submit" className="btn btn-primary btn-sm">Apply</button>
        </div>
      </form>

      {error && <p className="alert alert-bad">Error: {error.message}</p>}

      {rows.length > 0 && (
        <section aria-label="Results" className="card overflow-hidden">
          <ul className="flex flex-col">
            {rows.map((row) => (
              <li
                key={row.id}
                className="flex flex-col gap-2 border-b border-line px-4 py-3.5 last:border-b-0 md:flex-row md:items-center md:justify-between md:gap-4 md:px-5"
              >
                <div className="flex min-w-0 flex-col gap-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <a
                      href={row.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex min-w-0 items-center gap-1.5 font-semibold text-text hover:text-accent-fg"
                    >
                      {row.title}
                      <Icon name="external" size={13} />
                    </a>
                    <span className="chip chip-accent !h-5 !text-[11px]">{row.category ?? "Other"}</span>
                    {row.status !== "new" && (
                      <span className="chip chip-good !h-5 !text-[11px]">{row.status}</span>
                    )}
                  </div>
                  <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[13px] text-text-3">
                    <span className="font-medium text-text-2">{row.company_name ?? "Unknown company"}</span>
                    {row.occupation && <span>{row.occupation}</span>}
                    <span className="inline-flex items-center gap-1">
                      <Icon name="pin" size={13} />
                      {row.is_remote
                        ? "Remote"
                        : `${row.location ?? "Berlin"} · ${row.distance_km === null ? "distance unknown" : `${row.distance_km} km`}`}
                    </span>
                    {pay(row) && <span className="font-num text-text-2">{pay(row)}</span>}
                    <span className="inline-flex items-center gap-1">
                      <Icon name="clock" size={13} />
                      <PublishedDate iso={row.posted_at} />
                    </span>
                    <span>{row.sources_seen.join(", ")}</span>
                  </div>
                </div>
                <div className="flex shrink-0 gap-1.5">
                  {(
                    [
                      ["saved", "Save"],
                      ["applied", "Applied"],
                      ["dismissed", "Dismiss"],
                    ] as const
                  ).map(([status, label]) => (
                    // Pressing the active status again puts the row back to "new".
                    <form
                      key={status}
                      action={setMinijobStatus.bind(null, row.id, row.status === status ? "new" : status)}
                    >
                      <button
                        type="submit"
                        aria-pressed={row.status === status}
                        className={`btn btn-sm ${row.status === status ? "btn-primary" : "btn-secondary"}`}
                      >
                        {label}
                      </button>
                    </form>
                  ))}
                </div>
              </li>
            ))}
          </ul>
          <nav aria-label="Pagination" className="flex items-center justify-end gap-3 border-t border-line px-4 py-3">
            {query.page > 1 && <Link href={buildMinijobsHref(query, { page: query.page - 1 })}>Previous</Link>}
            <span className="text-[13px] text-text-2">
              Page <span className="font-num">{query.page}</span> of <span className="font-num">{pages}</span>
            </span>
            {query.page < pages && <Link href={buildMinijobsHref(query, { page: query.page + 1 })}>Next</Link>}
          </nav>
        </section>
      )}

      {rows.length === 0 && !error && (
        <p className="card p-6 text-sm text-text-2">
          {filtered ? "No Minijobs match these filters." : "No Minijobs yet. Run a search."}
        </p>
      )}
    </main>
  );
}
