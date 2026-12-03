import { useState } from "react";
import { Link } from "react-router-dom";
import {
  PieChart,
  Pie,
  Cell,
  ResponsiveContainer,
  Tooltip,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
} from "recharts";
import {
  ListFilter,
  Download,
  ArrowUpRight,
  Layers,
  ScanLine,
  TextSearch,
  MapPin,
  GitBranch,
} from "lucide-react";
import { useData, base, percent, categories, type Identity } from "./api";
import { Panel, Title, CaseTable, Loading, ErrorBox, Empty, Pages } from "./ui";
type Filters = Record<string, string>;
function query(f: Filters) {
  return new URLSearchParams(Object.entries(f).filter(([, v]) => v)).toString();
}
function FiltersBar({
  f,
  set,
  extra = false,
}: {
  f: Filters;
  set: (f: Filters) => void;
  extra?: boolean;
}) {
  const props = useData("/properties");
  const opts: Record<string, [string, string][]> = {
    category: Object.entries(categories),
    property: (props.data || []).map((p: any) => [p.code, p.name]),
    region: [
      ...new Set<string>((props.data || []).map((p: any) => p.region)),
    ].map((v) => [v, v]),
    status: [
      "Validated",
      "Approved",
      "Rejected",
      "Manual review",
      "Returned",
      "Processing error",
      "Processing",
    ].map((v) => [v, v]),
    population: [
      ["demo", "Synthetic"],
      ["actual", "Actual"],
    ],
  };
  return (
    <div className="filters">
      <ListFilter size={16} />
      {Object.entries(opts).map(([k, values]) => (
        <select
          key={k}
          aria-label={k}
          value={f[k] || ""}
          onChange={(e) => set({ ...f, [k]: e.target.value })}
        >
          <option value="">
            {k === "population"
              ? "All data"
              : "All " +
                {
                  category: "categories",
                  property: "properties",
                  region: "regions",
                  status: "statuses",
                }[k]}
          </option>
          {values.map(([v, l]) => (
            <option key={v} value={v}>
              {l}
            </option>
          ))}
        </select>
      ))}
      <input
        aria-label="Quarter"
        placeholder="FY2026-27 Q1"
        value={f.quarter || ""}
        onChange={(e) => set({ ...f, quarter: e.target.value })}
      />
      {extra && (
        <>
          <label>
            From{" "}
            <input
              aria-label="Expiry from"
              type="date"
              onChange={(e) => set({ ...f, expiry_from: e.target.value })}
            />
          </label>
          <label>
            To{" "}
            <input
              aria-label="Expiry to"
              type="date"
              onChange={(e) => set({ ...f, expiry_to: e.target.value })}
            />
          </label>
        </>
      )}
    </div>
  );
}
const palette = [
  "#267769",
  "#e2a02b",
  "#ab5850",
  "#64769a",
  "#b77e54",
  "#788496",
];
const labels: Record<string, string> = {
  "RC-CATEGORY": "Wrong category",
  "RC-PROPERTY": "Property mismatch",
  "RC-BLANK": "Blank or illegible",
};
function Shares({
  rows,
  category = false,
}: {
  rows: any[];
  category?: boolean;
}) {
  return rows.length ? (
    <div className="shares">
      {rows.map((r) => (
        <div key={r.name}>
          <div>
            <strong>{category ? categories[r.name] : r.name}</strong>
            <span>
              {r.validated} / {r.total} <b>{percent(r.validated / r.total)}</b>
            </span>
          </div>
          <div className="track">
            <i style={{ width: percent(r.validated / r.total) }} />
          </div>
        </div>
      ))}
    </div>
  ) : (
    <Empty />
  );
}
export function Dashboard({ user }: { user: Identity }) {
  const [f, set] = useState<Filters>({});
  const q = query(f);
  const data = useData("/dashboard?" + q);
  const d = data.data;
  const metrics = d
    ? ([
        [
          "Certificates processed",
          String(d.processed),
          d.demo + " synthetic cases",
          Layers,
        ],
        [
          "Classification accuracy",
          percent(d.benchmark.classification?.value),
          "Benchmark · target " + percent(d.benchmark.classification?.target),
          ScanLine,
        ],
        [
          "Extraction accuracy",
          percent(d.benchmark.extraction?.value),
          "Benchmark · target " + percent(d.benchmark.extraction?.target),
          TextSearch,
        ],
        [
          "Property match accuracy",
          percent(d.benchmark.property_matching?.value),
          "Benchmark · target " +
            percent(d.benchmark.property_matching?.target),
          MapPin,
        ],
        [
          "Straight-through rate",
          percent(d.straight_through),
          "Automated run outcomes",
          GitBranch,
        ],
      ] as const)
    : [];
  const mix = d
    ? Object.entries(d.outcomes)
        .map(([k, v]) => ({ name: labels[k] || k, value: v as number }))
        .sort((a, b) => b.value - a.value)
    : [];
  return (
    <>
      <Title
        title="Compliance Control Tower"
        sub="Certificate verification across your cinema properties."
      >
        {user.permissions.includes("export") && (
          <a className="button" href={base + "/reports/export?" + q}>
            <Download size={15} />
            Export report
          </a>
        )}
        {user.permissions.includes("submit") && (
          <Link className="button primary" to="/upload">
            Upload certificate <ArrowUpRight size={16} />
          </Link>
        )}
      </Title>
      <FiltersBar f={f} set={set} />
      {data.isLoading ? (
        <Loading />
      ) : data.error ? (
        <ErrorBox error={data.error} retry={data.refetch} />
      ) : (
        <>
          <div className="section-label">
            Portfolio overview{" "}
            <span>
              {d.benchmark_synthetic
                ? "Accuracy measured on synthetic benchmark"
                : "Benchmark accuracy"}
            </span>
          </div>
          <div className="kpis">
            {metrics.map(([label, v, sub, Icon]) => (
              <div key={label}>
                <Icon size={18} />
                <h3>{label}</h3>
                <strong>{v}</strong>
                <small>{sub}</small>
              </div>
            ))}
          </div>
          <div className="grid two">
            <Panel
              title="Validation outcome mix"
              action={<span className="caption">Current cases</span>}
            >
              {mix.length ? (
                <div className="mix">
                  <div className="donut">
                    <ResponsiveContainer width="100%" height={166}>
                      <PieChart>
                        <Pie
                          data={mix}
                          dataKey="value"
                          innerRadius={52}
                          outerRadius={72}
                          startAngle={90}
                          endAngle={-270}
                          paddingAngle={2}
                          isAnimationActive={false}
                        >
                          {mix.map((x, i) => (
                            <Cell
                              key={x.name}
                              fill={palette[i % palette.length]}
                            />
                          ))}
                        </Pie>
                        <Tooltip />
                      </PieChart>
                    </ResponsiveContainer>
                    <div>
                      <b>{d.total}</b>
                      <small>CASES</small>
                    </div>
                  </div>
                  <div className="legend">
                    {mix.map((x, i) => (
                      <div key={x.name}>
                        <i
                          style={{ background: palette[i % palette.length] }}
                        />
                        {x.name}
                        <b>{x.value}</b>
                      </div>
                    ))}
                  </div>
                </div>
              ) : (
                <Empty />
              )}
            </Panel>
            <Panel
              title="Compliance by category"
              action={<span className="caption">Validated share</span>}
            >
              <Shares rows={d.categories} category />
            </Panel>
          </div>
          <div className="grid wide">
            <Panel
              title="Recent compliance cases"
              action={
                <Link to="/cases">
                  View all <ArrowUpRight size={13} />
                </Link>
              }
            >
              <CaseTable rows={d.recent} compact />
            </Panel>
            <Panel
              title="Expiry pipeline"
              action={
                <Link aria-label="Open expiry pipeline" to="/expiry">
                  <ArrowUpRight size={16} />
                </Link>
              }
            >
              <div className="horizons">
                {[
                  "Expired",
                  "0–30 days",
                  "31–60 days",
                  "61–90 days",
                  "Beyond 90 days",
                ].map((x, i) => (
                  <div
                    key={x}
                    style={{
                      borderColor: [
                        "#bf5550",
                        "#d48337",
                        "#d6a94d",
                        "#7185a3",
                        "#267769",
                      ][i],
                    }}
                  >
                    <span>{x}</span>
                    <b>{d.expiry[x] || 0}</b>
                  </div>
                ))}
              </div>
            </Panel>
          </div>
          <div className="grid two">
            <Panel title="Compliance by property">
              <Shares rows={d.properties} />
            </Panel>
            <Panel title="Quarterly compliance trend">
              <ResponsiveContainer width="100%" height={200}>
                <BarChart
                  data={d.quarters}
                  margin={{ top: 20, right: 25, left: -20, bottom: 0 }}
                >
                  <CartesianGrid vertical={false} stroke="#e8ebf0" />
                  <XAxis dataKey="name" fontSize={11} />
                  <YAxis allowDecimals={false} fontSize={11} />
                  <Tooltip />
                  <Bar dataKey="total" name="Cases" fill="#a8b4c6" />
                  <Bar dataKey="validated" name="Validated" fill="#247869" />
                </BarChart>
              </ResponsiveContainer>
            </Panel>
          </div>
        </>
      )}
    </>
  );
}
export function Cases({ mode }: { mode: string }) {
  const [f, setFilters] = useState<Filters>({});
  const [page, setPage] = useState(1);
  const set = (value: Filters) => {
    setPage(1);
    setFilters(value);
  };
  const path =
    mode === "rejections"
      ? "rejections"
      : mode === "expiry"
        ? "expiry"
        : "cases";
  const data = useData(
    "/" +
      path +
      "?" +
      query({
        ...f,
        page: String(page),
        size: "12",
        ...(mode === "workbench"
          ? { status: f.status ?? "Manual review" }
          : {}),
      }),
  );
  const title = {
    cases: "Compliance Cases",
    rejections: "Rejection Queue",
    expiry: "Expiry Pipeline",
    workbench: "Validation Workbench",
  }[mode];
  return (
    <>
      <Title
        title={title || "Cases"}
        sub={
          mode === "workbench"
            ? "Select a case to inspect its certificate, evidence and validation decisions."
            : undefined
        }
      />
      <FiltersBar
        f={
          mode === "workbench"
            ? { ...f, status: f.status ?? "Manual review" }
            : f
        }
        set={set}
        extra
      />
      <Panel
        title="Case register"
        action={
          <input
            aria-label="Search cases"
            placeholder="Search case, property or number"
            value={f.q || ""}
            onChange={(e) => set({ ...f, q: e.target.value })}
          />
        }
      >
        {data.isLoading ? (
          <Loading />
        ) : data.error ? (
          <ErrorBox error={data.error} />
        ) : (
          <>
            <CaseTable rows={data.data.items} />
            <Pages
              page={page}
              size={12}
              total={data.data.total}
              set={setPage}
            />
          </>
        )}
      </Panel>
    </>
  );
}
