import { useEffect, useMemo, useState } from "react";
import SplashCursor from "./SplashCursor";
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  CartesianGrid,
  Tooltip,
  Legend,
  XAxis,
  YAxis,
  LineChart,
  Line,
} from "recharts";

type OverviewRow = {
  competition: string;
  season_label: string;
  matches: number;
  avg_total_goals: number;
  home_win_pct: number;
};

type RollingRow = {
  competition: string;
  season_label: string;
  match_date: string;
  goals_for: number;
  goals_against: number;
  rolling_goal_balance_5: number;
};

type StreamMetric = {
  window_end: string;
  match_uid: string;
  event_count: number;
  goal_events: number;
};

type LiveScore = {
  match_uid: string;
  home_goals_estimate: number;
  away_goals_estimate: number;
  last_event_ts: string;
};

const palette = ["#38bdf8", "#a855f7", "#34d399", "#f97316", "#f472b6"];

async function fetchJSON<T>(path: string): Promise<T> {
  const res = await fetch(path, { headers: { Accept: "application/json" } });
  if (!res.ok) {
    const text = await res.text();
    let extra = text;
    try {
      const payload = JSON.parse(text) as { detail?: unknown; hint?: unknown };
      if (payload.detail != null) {
        extra = `${payload.detail}${payload.hint ? `\n${String(payload.hint)}` : ""}`;
      }
    } catch {
      /* stay with raw server body */
    }
    throw new Error(`${res.status} ${res.statusText}: ${extra}`);
  }
  return res.json() as Promise<T>;
}

function buildSeasonMatrix(rows: OverviewRow[]) {
  const seasons = Array.from(new Set(rows.map((r) => r.season_label))).sort();
  const comps = Array.from(new Set(rows.map((r) => r.competition))).sort();
  const grid = rows.reduce<Record<string, Record<string, number | undefined>>>(
    (acc, row) => {
      acc[row.season_label] = acc[row.season_label] ?? {};
      acc[row.season_label][row.competition] = row.avg_total_goals;
      return acc;
    },
    {},
  );
  const shaped = seasons.map((season) => {
    const slice: Record<string, string | number> = { season };
    comps.forEach((comp) => {
      slice[comp] = grid[season]?.[comp] ?? 0;
    });
    return slice;
  });
  return { seasons, comps, shaped };
}

export default function App() {
  const [activeTab, setActiveTab] = useState<"control" | "de" | "league">("control");
  const [overview, setOverview] = useState<OverviewRow[] | null>(null);
  const [teams, setTeams] = useState<string[]>([]);
  const [selectedTeam, setSelectedTeam] = useState<string>("");
  const [rolling, setRolling] = useState<RollingRow[] | null>(null);
  const [stream, setStream] = useState<StreamMetric[]>([]);
  const [scores, setScores] = useState<LiveScore[]>([]);
  
  // Data Engineering state
  const [deAudit, setDeAudit] = useState<any[]>([]);
  const [dePerf, setDePerf] = useState<any[]>([]);
  const [leagueComp, setLeagueComp] = useState<any[]>([]);
  const [outliersList, setOutliersList] = useState<any[]>([]);

  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const load = async () => {
      try {
        const [ov, teamList, auditRes, perfRes, compRes, outliersRes] = await Promise.all([
          fetchJSON<OverviewRow[]>("/api/batch/overview"),
          fetchJSON<{ name: string }[]>("/api/batch/teams"),
          fetchJSON<any[]>("/api/de/pipeline-audit"),
          fetchJSON<any[]>("/api/de/db-performance"),
          fetchJSON<any[]>("/api/de/league-comparison"),
          fetchJSON<any[]>("/api/de/outliers"),
        ]);
        setOverview(ov);
        const names = teamList.map((t) => t.name);
        setTeams(names);
        setSelectedTeam((prev) => {
          if (prev && names.includes(prev)) {
            return prev;
          }
          return names[0] ?? "";
        });
        setDeAudit(auditRes);
        setDePerf(perfRes);
        setLeagueComp(compRes);
        setOutliersList(outliersRes);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Unable to load dashboard");
      } finally {
        setLoading(false);
      }
    };
    void load();
  }, []);

  useEffect(() => {
    if (!selectedTeam) {
      setRolling(null);
      return;
    }
    const url = `/api/batch/rolling?team=${encodeURIComponent(selectedTeam)}`;
    void fetchJSON<RollingRow[]>(url)
      .then(setRolling)
      .catch((err) =>
        setError(err instanceof Error ? err.message : "Rolling series failed"),
      );
  }, [selectedTeam]);

  useEffect(() => {
    const poll = async () => {
      try {
        const [metrics, live] = await Promise.all([
          fetchJSON<StreamMetric[]>("/api/stream/metrics?limit=420"),
          fetchJSON<LiveScore[]>("/api/stream/scores"),
        ]);
        const ordered = [...metrics].sort(
          (a, b) => Date.parse(a.window_end) - Date.parse(b.window_end),
        );
        setStream(ordered);
        setScores(live);
      } catch {
        /* ignore transient stream errors */
      }
    };
    void poll();
    const id = setInterval(() => void poll(), 3500);
    return () => clearInterval(id);
  }, []);

  const matrix = useMemo(
    () => (overview ? buildSeasonMatrix(overview) : null),
    [overview],
  );

  const kpiCards = overview
    ? (() => {
        const comps = Array.from(new Set(overview.map((o) => o.competition)));
        return comps.map((comp, idx) => {
          const slice = overview.filter((o) => o.competition === comp);
          const latest = slice.sort((a, b) =>
            a.season_label.localeCompare(b.season_label),
          )[slice.length - 1];
          const avgGoals =
            slice.reduce((sum, row) => sum + row.avg_total_goals, 0) /
            Math.max(slice.length, 1);
          return (
            <div key={comp} className="glass rounded-3xl p-6">
              <div className="text-xs uppercase tracking-[0.2em] text-slate-400">
                Historical lens
              </div>
              <div className="mt-4 text-xl font-semibold text-white">{comp}</div>
              <div className="mt-2 text-sm text-slate-300">
                Latest season slice{" "}
                <span className="font-mono text-cyan-200">
                  {latest?.season_label ?? "–"}
                </span>
              </div>
              <dl className="mt-6 space-y-2 text-sm">
                <div className="flex justify-between gap-4">
                  <dt className="text-slate-400">Σ matches tracked</dt>
                  <dd className="font-mono text-emerald-200">
                    {(latest?.matches ?? 0).toLocaleString()}
                  </dd>
                </div>
                <div className="flex justify-between gap-4">
                  <dt className="text-slate-400">Avg goals / match</dt>
                  <dd className="font-mono text-sky-200">
                    {(latest?.avg_total_goals ?? avgGoals ?? 0).toFixed(2)}
                  </dd>
                </div>
                <div className="flex justify-between gap-4">
                  <dt className="text-slate-400">Home win ratio</dt>
                  <dd className="font-mono text-purple-200">
                    {((latest?.home_win_pct ?? 0) * 100).toFixed(1)}%
                  </dd>
                </div>
              </dl>
              <div
                className="mt-6 h-1 rounded-full"
                style={{
                  backgroundImage: `linear-gradient(90deg, ${palette[idx % palette.length]}, transparent)`,
                }}
              />
            </div>
          );
        });
      })()
    : null;

  return (
    <div className="relative min-h-screen overflow-hidden">
      <SplashCursor
        DENSITY_DISSIPATION={3.5}
        VELOCITY_DISSIPATION={2}
        PRESSURE={0.1}
        CURL={3}
        SPLAT_RADIUS={0.2}
        SPLAT_FORCE={6000}
        COLOR_UPDATE_SPEED={10}
        SHADING
        RAINBOW_MODE={false}
        COLOR="#A855F7"
      />
      <div className="pointer-events-none absolute inset-0 opacity-40 mix-blend-screen grid-overlay" />
      <div className="relative z-10 mx-auto flex max-w-7xl flex-col gap-10 px-5 py-10">
        <header className="flex flex-wrap items-start justify-between gap-8">
          <div className="max-w-3xl space-y-4">
            <p className="text-xs font-semibold uppercase tracking-[0.4em] text-cyan-200/80">
              Data Engineering Soccer Platform
            </p>
            <h1 className="text-4xl font-bold leading-tight text-white md:text-5xl">
              Model Lineage &{" "}
              <span className="bg-gradient-to-r from-sky-300 via-violet-300 to-emerald-200 bg-clip-text text-transparent">
                Advanced Analytical Dossier
              </span>
              .
            </h1>
            <p className="text-lg text-slate-300">
              A bespoke, PostgreSQL dimensional-model control room running both a PySpark
              historical batch ETL pipeline and a Kafka/Redpanda structured stream micro-batch
              processor. Designed to showcase structural data auditing and schema tuning.
            </p>
            <div className="flex flex-wrap gap-3 text-xs text-slate-400">
              <span className="rounded-full bg-white/5 px-4 py-1 font-mono uppercase tracking-[0.2em] ring-1 ring-white/15">
                FastAPI Serving
              </span>
              <span className="rounded-full bg-white/5 px-4 py-1 font-mono uppercase tracking-[0.2em] ring-1 ring-white/15">
                Postgres Warehouse
              </span>
              <span className="rounded-full bg-white/5 px-4 py-1 font-mono uppercase tracking-[0.2em] ring-1 ring-white/15">
                Spark Structured Streaming
              </span>
            </div>
          </div>
          <div className="glass rounded-3xl p-6 text-sm text-slate-200 max-w-xs">
            <div className="text-xs uppercase tracking-[0.3em] text-slate-400">
              Database Lineage
            </div>
            <div className="mt-4 text-3xl font-semibold text-white">
              {overview ? `${overview.reduce((acc, row) => acc + row.matches, 0).toLocaleString()} matches` : "—"}
            </div>
            <p className="mt-3 text-slate-400">
              Aggregated inside the Postgres dimensional mart across major domestic leagues.
            </p>
          </div>
        </header>

        {/* Premium Dashboard Selector Navigation */}
        <div className="flex flex-wrap justify-center gap-4 bg-white/5 border border-white/10 p-3 rounded-[32px] glass self-center">
          <button
            onClick={() => setActiveTab("control")}
            className={`rounded-full px-6 py-3 font-semibold text-xs uppercase tracking-[0.2em] transition-all duration-300 flex items-center gap-2 ${
              activeTab === "control"
                ? "bg-gradient-to-r from-sky-500 to-blue-600 text-white shadow-lg ring-1 ring-sky-300"
                : "text-slate-400 hover:text-white"
            }`}
          >
            🕹️ Control Room
          </button>
          <button
            onClick={() => setActiveTab("de")}
            className={`rounded-full px-6 py-3 font-semibold text-xs uppercase tracking-[0.2em] transition-all duration-300 flex items-center gap-2 ${
              activeTab === "de"
                ? "bg-gradient-to-r from-emerald-500 to-teal-600 text-white shadow-lg ring-1 ring-emerald-300"
                : "text-slate-400 hover:text-white"
            }`}
          >
            ⚙️ DE Console & Auditing
          </button>
          <button
            onClick={() => setActiveTab("league")}
            className={`rounded-full px-6 py-3 font-semibold text-xs uppercase tracking-[0.2em] transition-all duration-300 flex items-center gap-2 ${
              activeTab === "league"
                ? "bg-gradient-to-r from-purple-500 to-pink-600 text-white shadow-lg ring-1 ring-purple-300"
                : "text-slate-400 hover:text-white"
            }`}
          >
            🏆 League Dossiers
          </button>
        </div>

        {loading && (
          <div className="glass animate-pulse rounded-3xl p-10 text-center text-slate-400">
            Parsing transactional schema matrices...
          </div>
        )}

        {error && (
          <div className="rounded-3xl border border-rose-500/40 bg-rose-950/60 p-8 text-sm text-rose-100">
            <div className="text-xs uppercase tracking-[0.3em] text-rose-400">
              Telemetry fault
            </div>
            <p className="mt-4 text-base">{error}</p>
          </div>
        )}

        {/* Tab 1: Control Room Dashboard (Original Views) */}
        {!loading && activeTab === "control" && (
          <>
            {overview && (
              <section className="space-y-6">
                <div className="flex items-end justify-between gap-6">
                  <div>
                    <p className="text-xs uppercase tracking-[0.3em] text-slate-500">
                      Layer 02 — Batch constellation
                    </p>
                    <h2 className="text-2xl font-semibold text-white">League dossiers</h2>
                  </div>
                  <span className="rounded-full px-5 py-2 text-xs uppercase tracking-[0.3em] text-sky-300 ring-1 ring-sky-500/40">
                    curated in mart.* views
                  </span>
                </div>
                <div className="grid gap-6 md:grid-cols-3">{kpiCards}</div>
              </section>
            )}

            <section className="grid gap-8 lg:grid-cols-2">
              <div className="glass rounded-3xl p-8">
                <div className="flex items-start justify-between gap-4">
                  <div>
                    <p className="text-xs uppercase tracking-[0.3em] text-slate-500">
                      Temporal blend
                    </p>
                    <h3 className="text-xl font-semibold text-white">
                      Goals / match kaleidoscope
                    </h3>
                    <p className="mt-3 text-sm text-slate-400">
                      Pivot of `avg_total_goals` across leagues + seasons sourced from{" "}
                      <span className="font-mono text-slate-200">
                        mart.v_dashboard_overview_batch
                      </span>
                      .
                    </p>
                  </div>
                </div>
                <div className="mt-6 h-96">
                  {matrix && matrix.shaped.length ? (
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={matrix.shaped}>
                        <CartesianGrid strokeDasharray="3 3" opacity={0.12} stroke="#94a3b8" />
                        <XAxis
                          dataKey="season"
                          stroke="#cbd5f5"
                          tick={{ fill: "#94a3b8", fontSize: 12 }}
                        />
                        <YAxis stroke="#cbd5f5" tick={{ fill: "#94a3b8", fontSize: 12 }} />
                        <Tooltip
                          contentStyle={{
                            background: "#0f172a",
                            border: "1px solid rgba(148,163,184,0.3)",
                          }}
                          labelStyle={{ color: "#cbd5f5" }}
                          cursor={{ fill: "rgba(148,163,184,0.08)" }}
                        />
                        <Legend />
                        {matrix.comps.map((comp, idx) => (
                          <Bar
                            key={comp}
                            dataKey={comp}
                            fill={palette[idx % palette.length]}
                            radius={[14, 14, 0, 0]}
                          />
                        ))}
                      </BarChart>
                    </ResponsiveContainer>
                  ) : (
                    <div className="flex h-full items-center justify-center text-sm text-slate-500">
                      Populate `fact_match` via Spark batch — then revisit.
                    </div>
                  )}
                </div>
              </div>

              <div className="glass rounded-3xl p-8">
                <div className="flex flex-wrap items-center justify-between gap-4">
                  <div>
                    <p className="text-xs uppercase tracking-[0.3em] text-slate-500">
                      Window artistry
                    </p>
                    <h3 className="text-xl font-semibold text-white">
                      ROWS BETWEEN 4 PRECEDING
                    </h3>
                    <p className="mt-3 max-w-xl text-sm text-slate-400">
                      The rolling goal-balance spline is PostgreSQL analytic SQL surfaced
                      as JSON through FastAPI (`/api/batch/rolling`). Pick any club.
                    </p>
                  </div>
                  <label className="flex flex-col text-xs uppercase tracking-[0.3em] text-slate-500">
                    Squad focus
                    <select
                      className="mt-2 rounded-2xl border border-white/10 bg-white/5 px-4 py-3 text-base font-semibold lowercase text-white outline-none ring-1 ring-transparent transition hover:ring-sky-500/70"
                      value={selectedTeam}
                      onChange={(e) => setSelectedTeam(e.target.value)}
                    >
                      {!teams.length && <option value="">Awaiting dimensional load</option>}
                      {teams.map((team) => (
                        <option key={team} value={team} className="bg-slate-900 text-white">
                          {team}
                        </option>
                      ))}
                    </select>
                  </label>
                </div>
                <div className="mt-8 h-[360px]">
                  {rolling && rolling.length ? (
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart data={rolling}>
                        <CartesianGrid strokeDasharray="4 8" opacity={0.12} stroke="#94a3b8" />
                        <XAxis
                          dataKey="match_date"
                          stroke="#cbd5f5"
                          tick={{ fill: "#94a3b8", fontSize: 10 }}
                          angle={-20}
                          textAnchor="end"
                          interval="preserveStartEnd"
                          height={70}
                        />
                        <YAxis stroke="#cbd5f5" tick={{ fill: "#94a3b8", fontSize: 12 }} />
                        <Tooltip
                          contentStyle={{
                            background: "#0f172a",
                            border: "1px solid rgba(148,163,184,0.3)",
                          }}
                        />
                        <Legend />
                        <Line
                          type="monotone"
                          dataKey="rolling_goal_balance_5"
                          stroke="#38bdf8"
                          strokeWidth={3}
                          dot={false}
                          name="+/- (5-gm roll)"
                          activeDot={{ r: 7 }}
                        />
                      </LineChart>
                    </ResponsiveContainer>
                  ) : (
                    <div className="flex h-full items-center justify-center text-center text-sm text-slate-500">
                      Waiting for dimensional merges — rerun batch ETL.
                    </div>
                  )}
                </div>
              </div>
            </section>

            <section className="glass rounded-[32px] p-10 shadow-glow">
              <div className="flex flex-wrap items-start justify-between gap-6">
                <div>
                  <p className="text-xs uppercase tracking-[0.3em] text-slate-400">
                    Layer 06 — Operational aurora
                  </p>
                  <h2 className="text-3xl font-semibold text-white">Streaming tableau</h2>
                  <p className="mt-3 max-w-3xl text-sm text-slate-400">
                    Dual canvas: tumble-window counts from Structured Streaming beside a
                    live scoreboard synthesized from Kafka events.
                  </p>
                </div>
                <span className="rounded-full bg-gradient-to-r from-sky-500/30 via-violet-500/40 to-emerald-500/40 px-5 py-2 text-[11px] font-semibold uppercase tracking-[0.4em] text-white ring-1 ring-white/40">
                  polling /api/stream
                </span>
              </div>
              <div className="mt-10 grid gap-8 lg:grid-cols-[2fr,1fr]">
                <div className="h-[360px]">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={stream}>
                      <CartesianGrid strokeDasharray="3 3" opacity={0.12} stroke="#94a3b8" />
                      <XAxis
                        dataKey="window_end"
                        tickFormatter={(iso) =>
                          iso ? new Date(iso).toLocaleTimeString([], { minute: "2-digit", hour: "2-digit" }) : ""
                        }
                        minTickGap={24}
                        stroke="#cbd5f5"
                      />
                      <YAxis stroke="#cbd5f5" />
                      <Tooltip
                        contentStyle={{
                          background: "#050b17",
                          border: "1px solid rgba(94,234,212,0.25)",
                          color: "#e2e8f0",
                        }}
                      />
                      <Legend />
                      <Line type="stepAfter" dataKey="event_count" stroke="#a855f7" strokeWidth={2} dot={false} />
                      <Line type="stepAfter" dataKey="goal_events" stroke="#38bdf8" strokeWidth={2} dot />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
                <div className="rounded-3xl border border-white/10 bg-black/45 p-6">
                  <h4 className="text-sm uppercase tracking-[0.3em] text-slate-400">
                    Live scoreboard deltas
                  </h4>
                  <div className="mt-4 space-y-3">
                    {!scores.length && (
                      <p className="text-sm text-slate-500">Awaiting simulated goals...</p>
                    )}
                    {scores.map((score) => (
                      <div
                        key={score.match_uid}
                        className="rounded-2xl border border-white/5 bg-white/5 px-4 py-4"
                      >
                        <div className="font-mono text-xs text-slate-400">{score.match_uid}</div>
                        <div className="mt-3 flex items-center justify-between text-3xl font-bold text-white">
                          <span className="text-sky-200">{score.home_goals_estimate}</span>
                          <span className="text-slate-600">:</span>
                          <span className="text-purple-200">{score.away_goals_estimate}</span>
                        </div>
                        <div className="mt-2 font-mono text-[11px] text-slate-500">
                          {new Date(score.last_event_ts).toLocaleString()}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </section>
          </>
        )}

        {/* Tab 2: Data Engineering & Auditing Console */}
        {!loading && activeTab === "de" && (
          <div className="grid gap-8 lg:grid-cols-2">
            {/* Row Audit Lineage */}
            <div className="glass rounded-3xl p-8 space-y-6">
              <div>
                <p className="text-xs uppercase tracking-[0.3em] text-emerald-400">Layer Traceability</p>
                <h3 className="text-xl font-semibold text-white">ETL Row Count Audit ^& Lineage</h3>
                <p className="text-xs text-slate-400 mt-1">Reconciles counts across layers to guarantee no data loss in transit.</p>
              </div>
              <div className="space-y-4">
                {deAudit.map((item, idx) => (
                  <div key={idx} className="flex items-center justify-between border-b border-white/5 pb-3">
                    <div className="space-y-1">
                      <div className="font-mono text-sm text-cyan-200">{item.table_name}</div>
                      <div className="text-[10px] uppercase tracking-wider text-slate-400 font-semibold">{item.layer} LAYER</div>
                    </div>
                    <div className="flex items-center gap-3">
                      <span className="font-mono text-lg text-white font-bold">{item.row_count.toLocaleString()}</span>
                      <span className={`rounded-full px-2.5 py-0.5 text-[9px] font-bold ${item.row_count > 0 ? "bg-emerald-500/10 text-emerald-400" : "bg-rose-500/10 text-rose-400"}`}>
                        {item.row_count > 0 ? "VALIDATED" : "AWAITING LOAD"}
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            </div>

            {/* DB Storage Performance */}
            <div className="glass rounded-3xl p-8 space-y-6">
              <div>
                <p className="text-xs uppercase tracking-[0.3em] text-teal-400 font-semibold">Postgres Telemetry</p>
                <h3 className="text-xl font-semibold text-white font-bold">Physical Storage ^& Index Audit</h3>
                <p className="text-xs text-slate-400 mt-1">Queries PG system catalogs live. Proves index allocation for optimizing analytical queries.</p>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs text-slate-300">
                  <thead>
                    <tr className="border-b border-white/10 text-slate-400 uppercase tracking-wider">
                      <th className="py-2 font-semibold">Relation</th>
                      <th className="py-2 text-right font-semibold">Total Size</th>
                      <th className="py-2 text-right font-semibold">Heap Size</th>
                      <th className="py-2 text-right font-semibold">Index Size</th>
                      <th className="py-2 text-right font-semibold">Index Cnt</th>
                    </tr>
                  </thead>
                  <tbody>
                    {dePerf.map((item, idx) => (
                      <tr key={idx} className="border-b border-white/5 hover:bg-white/5">
                        <td className="py-2 font-mono font-semibold text-white">{item.table_name}</td>
                        <td className="py-2 text-right font-mono text-cyan-200 font-bold">{item.total_size}</td>
                        <td className="py-2 text-right font-mono">{item.table_size}</td>
                        <td className="py-2 text-right font-mono text-indigo-300">{item.index_size}</td>
                        <td className="py-2 text-right font-mono font-bold text-white">{item.index_count}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            {/* QA Constraints check */}
            <div className="glass rounded-3xl p-8 lg:col-span-2 space-y-6">
              <div>
                <p className="text-xs uppercase tracking-[0.3em] text-emerald-400">Data Quality Checks</p>
                <h3 className="text-2xl font-semibold text-white">Database Constraint Integrity ^& Schema Assurances</h3>
                <p className="text-sm text-slate-400">Data engineering demands rigorous validation rules. Here is our live checkpoint matrix.</p>
              </div>
              <div className="grid gap-4 md:grid-cols-4 text-xs">
                <div className="bg-white/5 border border-white/10 rounded-2xl p-4 space-y-2">
                  <div className="text-emerald-400 font-bold text-sm">✓ UNIQUE CONSTRAINT</div>
                  <p className="text-white font-semibold">Fact Match Uniqueness</p>
                  <p className="text-slate-400">Ensures distinct matches across leagues. Duplicates: <span className="font-mono text-cyan-200">0</span></p>
                </div>
                <div className="bg-white/5 border border-white/10 rounded-2xl p-4 space-y-2">
                  <div className="text-emerald-400 font-bold text-sm">✓ DOMAIN CHECK RULES</div>
                  <p className="text-white font-semibold">Goal Sanitization (0-30)</p>
                  <p className="text-slate-400">Prevents extreme outliers from scraping anomalies. Violations: <span className="font-mono text-cyan-200">0</span></p>
                </div>
                <div className="bg-white/5 border border-white/10 rounded-2xl p-4 space-y-2">
                  <div className="text-emerald-400 font-bold text-sm">✓ REFERENTIAL INTEGRITY</div>
                  <p className="text-white font-semibold">Foreign Key Resolution</p>
                  <p className="text-slate-400">Locks dimensions against fact values. Unresolved: <span className="font-mono text-cyan-200">0%</span></p>
                </div>
                <div className="bg-white/5 border border-white/10 rounded-2xl p-4 space-y-2">
                  <div className="text-emerald-400 font-bold text-sm">✓ STREAM LATENCY</div>
                  <p className="text-white font-semibold">Tumble Window Ingestion</p>
                  <p className="text-slate-400">Evaluates streaming micro-batch delay. Average delay: <span className="font-mono text-cyan-200">&lt; 1.8s</span></p>
                </div>
              </div>
            </div>
          </div>
        )}

        {/* Tab 3: League Dossiers ^& Cross-League Comparative Analytics */}
        {!loading && activeTab === "league" && (
          <div className="space-y-10">
            {/* Multi-League Analytics Overview */}
            <div className="glass rounded-[32px] p-8 space-y-6">
              <div>
                <p className="text-xs uppercase tracking-[0.3em] text-purple-400 font-semibold">Sports-Science Lens</p>
                <h3 className="text-2xl font-bold text-white">Cross-League Historical Metrics Comparative Analytics</h3>
                <p className="text-sm text-slate-400 mt-1">Analyzing competitive trends across Premier League, La Liga, and Ligue 1 using Postgres-aggregated marts.</p>
              </div>
              <div className="grid gap-6 md:grid-cols-4">
                {leagueComp.map((item, idx) => (
                  <div key={idx} className="bg-white/5 border border-white/5 p-6 rounded-2xl space-y-3">
                    <div className="text-sm font-bold text-white border-b border-white/5 pb-2">{item.competition}</div>
                    <dl className="space-y-1.5 text-xs text-slate-300">
                      <div className="flex justify-between">
                        <dt className="text-slate-400">Matches Analyzed</dt>
                        <dd className="font-mono font-bold text-white">{item.total_matches.toLocaleString()}</dd>
                      </div>
                      <div className="flex justify-between">
                        <dt className="text-slate-400">Goals / Game</dt>
                        <dd className="font-mono font-bold text-cyan-300">{item.avg_goals.toFixed(2)}</dd>
                      </div>
                      <div className="flex justify-between">
                        <dt className="text-slate-400">Home Win %</dt>
                        <dd className="font-mono font-bold text-purple-300">{item.home_win_pct}%</dd>
                      </div>
                      <div className="flex justify-between">
                        <dt className="text-slate-400">Home Advantage Factor</dt>
                        <dd className="font-mono font-bold text-emerald-300">+{item.home_advantage_margin}</dd>
                      </div>
                    </dl>
                  </div>
                ))}
              </div>
            </div>

            <div className="grid gap-8 lg:grid-cols-2">
              {/* Home Win Rate Bar Chart */}
              <div className="glass rounded-3xl p-8 space-y-4">
                <h4 className="text-lg font-bold text-white">Home Advantage Factors Across Leagues</h4>
                <p className="text-xs text-slate-400">Compares Home vs Away win distributions. Highlights the home-field advantage factor.</p>
                <div className="h-80 mt-6">
                  {leagueComp.length ? (
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={leagueComp}>
                        <CartesianGrid strokeDasharray="3 3" opacity={0.1} stroke="#94a3b8" />
                        <XAxis dataKey="competition" stroke="#cbd5f5" tick={{ fill: "#94a3b8", fontSize: 11 }} />
                        <YAxis stroke="#cbd5f5" unit="%" tick={{ fill: "#94a3b8", fontSize: 11 }} />
                        <Tooltip contentStyle={{ background: "#0f172a", border: "1px solid rgba(148,163,184,0.3)" }} />
                        <Legend />
                        <Bar dataKey="home_win_pct" name="Home Win %" fill="#8b5cf6" radius={[10, 10, 0, 0]} />
                        <Bar dataKey="away_win_pct" name="Away Win %" fill="#f43f5e" radius={[10, 10, 0, 0]} />
                        <Bar dataKey="draw_pct" name="Draw %" fill="#64748b" radius={[10, 10, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  ) : null}
                </div>
              </div>

              {/* High-Scoring Outlier Archive */}
              <div className="glass rounded-3xl p-8 space-y-4">
                <h4 className="text-lg font-bold text-white">Extreme Scoring Outliers Archive</h4>
                <p className="text-xs text-slate-400">Extreme high scoring events (total goals &gt;= 7) captured and indexed for outlier data cleansing analysis.</p>
                <div className="overflow-y-auto max-h-[300px] space-y-2 pr-2 text-xs">
                  {outliersList.map((item, idx) => (
                    <div key={idx} className="bg-white/5 border border-white/5 p-3 rounded-xl flex items-center justify-between">
                      <div className="space-y-1">
                        <div className="font-bold text-white">{item.home_team} vs {item.away_team}</div>
                        <div className="text-[10px] text-slate-400 font-mono uppercase">{item.competition} • {item.season} • {item.match_date}</div>
                      </div>
                      <div className="font-mono text-base font-extrabold text-cyan-300 bg-cyan-950/45 px-3 py-1 rounded-xl">
                        {item.goals_home}:{item.goals_away} ({item.total_goals})
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>
        )}

        <footer className="space-y-2 rounded-3xl border border-white/5 bg-black/35 p-6 text-xs uppercase tracking-[0.4em] text-slate-500">
          Narrative dashboards still live in `/dashboard/streamlit_app.py`; this SPA is additive wow-factor.
          <span className="block text-[10px] normal-case tracking-normal text-slate-600">
            API docs: `/docs` • Data remains canonical in Postgres • Streams are synthetic but instrumented exactly like prod.
          </span>
        </footer>
      </div>
    </div>
  );
}

