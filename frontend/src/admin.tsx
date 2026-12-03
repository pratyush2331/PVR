import { useState, type FormEvent } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Download, Plus, Play, Search } from "lucide-react";
import {
  useData,
  post,
  download,
  dateText,
  percent,
  categories,
  base,
} from "./api";
import {
  Panel,
  Title,
  Field,
  Loading,
  ErrorBox,
  Empty,
  Pages,
  Badge,
} from "./ui";
type Row = Record<string, any>;
function Json({ v }: { v: unknown }) {
  return <pre>{JSON.stringify(v, null, 2)}</pre>;
}
function SearchBox({
  value,
  set,
}: {
  value: string;
  set: (s: string) => void;
}) {
  return (
    <label className="search">
      <Search size={15} />
      <input
        aria-label="Search registry"
        placeholder="Search properties"
        value={value}
        onChange={(e) => set(e.target.value)}
      />
    </label>
  );
}
function useSave() {
  const qc = useQueryClient(),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [notice, setNotice] = useState("");
  async function save(fn: () => Promise<unknown>, message: string) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await fn();
      await qc.invalidateQueries();
      setNotice(message);
      return true;
    } catch (e) {
      setError((e as Error).message);
      return false;
    } finally {
      setBusy(false);
    }
  }
  return {
    busy,
    save,
    feedback: (
      <>
        {error && <ErrorBox error={error} />}
        {notice && (
          <p className="notice" role="status">
            {notice}
          </p>
        )}
      </>
    ),
  };
}
export function Registry({ editable }: { editable: boolean }) {
  const list = useData("/properties"),
    [search, set] = useState(""),
    [draft, edit] = useState<Row | null>(null),
    s = useSave();
  const keys = [
    "code",
    "name",
    "address",
    "locality",
    "city",
    "state",
    "region",
    "entity",
    "aliases",
  ];
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!draft) return;
    const { code, aliases, ...rest } = draft;
    const ok = await s.save(
      () =>
        post(
          "/properties/" + encodeURIComponent(code),
          {
            ...Object.fromEntries(
              keys
                .filter((k) => !["code", "aliases"].includes(k))
                .map((k) => [k, rest[k]]),
            ),
            aliases: aliases
              .split(",")
              .map((a: string) => a.trim())
              .filter(Boolean),
            version: draft.version || 0,
          },
          "PUT",
        ),
      "Registry version published.",
    );
    if (ok) edit(null);
  }
  return (
    <>
      <Title
        title="Property Registry"
        sub="Registered premises, aliases and licence-holder identities."
      >
        <button
          onClick={() => download("property-registry.json", list.data || [])}
        >
          <Download size={15} />
          Export
        </button>
        {editable && (
          <button className="primary" onClick={() => edit({ aliases: "" })}>
            <Plus size={16} />
            Add property
          </button>
        )}
      </Title>
      {s.feedback}
      {draft && (
        <Panel title={draft.version ? "Edit property" : "New property"}>
          <form className="form formgrid" onSubmit={submit}>
            {keys.map((k) => (
              <Field
                key={k}
                name={k === "aliases" ? "Aliases (comma separated)" : k}
              >
                <input
                  required={k !== "aliases"}
                  disabled={k === "code" && !!draft.version}
                  value={draft[k] || ""}
                  onChange={(e) => edit({ ...draft, [k]: e.target.value })}
                />
              </Field>
            ))}
            <div className="inline">
              <button className="primary" disabled={s.busy}>
                Publish property
              </button>
              <button type="button" onClick={() => edit(null)}>
                Cancel
              </button>
            </div>
          </form>
        </Panel>
      )}
      <Panel
        title="Registered cinemas"
        action={<SearchBox value={search} set={set} />}
      >
        {list.isLoading ? (
          <Loading />
        ) : list.error ? (
          <ErrorBox error={list.error} />
        ) : (
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  {[
                    "Property",
                    "Code",
                    "Address",
                    "Region",
                    "Licence holder",
                    "Version",
                    "",
                  ].map((k) => (
                    <th key={k}>{k}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {list.data
                  .filter((r: Row) =>
                    Object.values(r)
                      .join(" ")
                      .toLowerCase()
                      .includes(search.toLowerCase()),
                  )
                  .map((r: Row) => (
                    <tr key={r.code}>
                      <td>
                        <b>{r.name}</b>
                        <small>{r.aliases.join(", ")}</small>
                      </td>
                      <td>{r.code}</td>
                      <td>
                        {r.address}
                        <small>
                          {r.city}, {r.state}
                        </small>
                      </td>
                      <td>{r.region}</td>
                      <td>{r.entity}</td>
                      <td>v{r.version}</td>
                      <td>
                        {editable && (
                          <button
                            onClick={() =>
                              edit({ ...r, aliases: r.aliases.join(", ") })
                            }
                          >
                            Edit
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>
    </>
  );
}
export function Configuration() {
  const config = useData("/configuration"),
    [draft, set] = useState(""),
    [reason, why] = useState(""),
    s = useSave();
  if (config.isLoading) return <Loading />;
  if (config.error) return <ErrorBox error={config.error} />;
  const c = config.data;
  return (
    <>
      <Title
        title="Categories and Schemas"
        sub="Published fields, mappings and validation thresholds."
      >
        <button
          onClick={() => {
            set(
              JSON.stringify(
                {
                  version: c.version,
                  rules: c.rules,
                  mappings: c.mappings,
                  schemas: c.schemas,
                },
                null,
                2,
              ),
            );
            why("");
          }}
        >
          Prepare release
        </button>
      </Title>
      {s.feedback}
      {draft !== "" && (
        <Panel title="Configuration release">
          <form
            className="form"
            onSubmit={async (e) => {
              e.preventDefault();
              if (
                await s.save(
                  () =>
                    post("/configuration", {
                      ...JSON.parse(draft),
                      justification: reason,
                    }),
                  "Configuration published.",
                )
              )
                set("");
            }}
          >
            <Field name="Release configuration (JSON)">
              <textarea
                className="code"
                rows={16}
                value={draft}
                onChange={(e) => set(e.target.value || " ")}
              />
            </Field>
            <Field name="Release justification">
              <input
                required
                minLength={3}
                value={reason}
                onChange={(e) => why(e.target.value)}
              />
            </Field>
            <div className="inline">
              <button className="primary" disabled={s.busy}>
                Publish release
              </button>
              <button type="button" onClick={() => set("")}>
                Cancel
              </button>
            </div>
          </form>
        </Panel>
      )}
      <div className="grid two">
        {Object.entries<Record<string, string>>(c.schemas).map(([key, v]) => (
          <Panel
            title={categories[key]}
            key={key}
            action={
              <span className="caption">{Object.keys(v).length} fields</span>
            }
          >
            <div className="form">
              <small>Recognized category · {c.mappings[key]}</small>
              <div className="chips">
                {Object.values(v).map((x) => (
                  <span key={x}>{x}</span>
                ))}
              </div>
            </div>
          </Panel>
        ))}
      </div>
      <Panel
        title="Validation settings"
        action={<small>Release {c.version.slice(0, 8)}</small>}
      >
        <Json v={c.rules} />
      </Panel>
      <Panel title="Reason codes">
        <dl className="form">
          {Object.entries<string>(c.reasons).map(([k, v]) => (
            <div key={k}>
              <dt>{k}</dt>
              <dd>{v}</dd>
            </div>
          ))}
        </dl>
      </Panel>
    </>
  );
}
export function Evaluations({ history }: { history: boolean }) {
  const runs = useData("/evaluations/runs"),
    datasets = useData("/evaluations/datasets"),
    [chosen, set] = useState(""),
    [compare, setCompare] = useState(""),
    [add, setAdd] = useState(false),
    [json, setJson] = useState(""),
    s = useSave(),
    [options, setOptions] = useState("{}");
  if (runs.isLoading || datasets.isLoading) return <Loading />;
  if (runs.error || datasets.error)
    return <ErrorBox error={runs.error || datasets.error} />;
  const r = runs.data.find((x: Row) => x.id === chosen) || runs.data[0],
    previous = runs.data.find((x: Row) => x.id === compare);
  return (
    <>
      <Title
        title={history ? "Evaluation Runs" : "Accuracy and Benchmarks"}
        sub="Agreement with labeled certificates in versioned evaluation datasets."
      >
        <button onClick={() => setAdd(!add)}>
          <Plus size={15} />
          Register dataset
        </button>
      </Title>
      {s.feedback}
      {add && (
        <Panel title="Register reviewed benchmark">
          <form
            className="form"
            onSubmit={async (e) => {
              e.preventDefault();
              if (
                await s.save(
                  () => post("/evaluations/datasets", JSON.parse(json)),
                  "Dataset registered.",
                )
              )
                setAdd(false);
            }}
          >
            <Field name="Dataset JSON (name, synthetic and records)">
              <textarea
                required
                rows={8}
                value={json}
                onChange={(e) => setJson(e.target.value)}
              />
            </Field>
            <button disabled={s.busy}>Register</button>
          </form>
        </Panel>
      )}
      <Panel title="Evaluation datasets">
        {datasets.data.map((d: Row) => (
          <div className="listrow" key={d.id}>
            <div>
              <strong>{d.name}</strong>
              <small>
                {d.synthetic ? "Synthetic fixtures" : "Reviewed records"} ·{" "}
                {d.count} documents
              </small>
            </div>
            <div className="inline">
              <button
                onClick={() =>
                  download(d.id + ".json", {
                    name: d.name,
                    synthetic: d.synthetic,
                    records: d.records,
                  })
                }
              >
                Export labels
              </button>
              <button
                disabled={s.busy}
                onClick={() =>
                  s.save(async () => {
                    const run = await post(
                      "/evaluations/datasets/" + d.id + "/run",
                      JSON.parse(options),
                    );
                    set(run.id);
                  }, "Evaluation complete.")
                }
              >
                <Play size={14} />
                Run
              </button>
            </div>
          </div>
        ))}
        <details className="record">
          <summary>Benchmark targets and comparison options</summary>
          <p>
            Use casefold, text_similarity, date_tolerance_days and targets to
            override the defaults.
          </p>
          <textarea
            aria-label="Evaluation options JSON"
            value={options}
            onChange={(e) => setOptions(e.target.value)}
          />
        </details>
      </Panel>
      {r ? (
        <>
          <div className="filters">
            <Field name="Run">
              <select value={r.id} onChange={(e) => set(e.target.value)}>
                {runs.data.map((x: Row) => (
                  <option key={x.id} value={x.id}>
                    {dateText(x.created)} · {x.id.slice(0, 8)}
                  </option>
                ))}
              </select>
            </Field>
            <Field name="Compare with">
              <select
                value={compare}
                onChange={(e) => setCompare(e.target.value)}
              >
                <option value="">None</option>
                {runs.data
                  .filter((x: Row) => x.id !== r.id)
                  .map((x: Row) => (
                    <option key={x.id} value={x.id}>
                      {x.id.slice(0, 8)}
                    </option>
                  ))}
              </select>
            </Field>
            <button onClick={() => download("evaluation-" + r.id + ".json", r)}>
              <Download size={15} />
              Export run
            </button>
          </div>
          <Panel
            title="Benchmark results"
            action={
              <small>
                {r.synthetic ? "Synthetic dataset" : "Reviewed dataset"}
              </small>
            }
          >
            <div className="scroll">
              <table>
                <thead>
                  <tr>
                    {[
                      "Metric",
                      "Measured",
                      "Target",
                      "Numerator / denominator",
                      ...(previous ? ["Comparison"] : []),
                    ].map((x) => (
                      <th key={x}>{x}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {Object.entries<Row>(r.metrics).map(([k, v]) => (
                    <tr key={k}>
                      <td>{k.replaceAll("_", " ")}</td>
                      <td>
                        <strong>{percent(v.value)}</strong>
                      </td>
                      <td>{percent(v.target)}</td>
                      <td>
                        {v.correct} / {v.total}
                      </td>
                      {previous && (
                        <td>{percent(previous.metrics[k]?.value)}</td>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Panel>
          <Panel title="Per-document results">
            {r.records.map((rec: Row, i: number) => (
              <details className="record" key={i}>
                <summary>
                  {rec.document_id.slice(0, 12)}{" "}
                  <Badge v={rec.status || "Processing error"} />{" "}
                  <small>{rec.differences.length} differences</small>
                </summary>
                <Json v={rec} />
              </details>
            ))}
          </Panel>
        </>
      ) : (
        <Empty message="Execute a dataset to measure the first run." />
      )}
    </>
  );
}
export function Audit() {
  const [page, set] = useState(1),
    [q, search] = useState(""),
    a = useData("/audit?size=15&page=" + page + "&q=" + encodeURIComponent(q));
  return (
    <>
      <Title title="Audit Trail" />
      <Panel
        title="Recorded actions"
        action={
          <input
            aria-label="Search events"
            placeholder="Search actions, actors or cases"
            value={q}
            onChange={(e) => {
              search(e.target.value);
              set(1);
            }}
          />
        }
      >
        {a.isLoading ? (
          <Loading />
        ) : a.error ? (
          <ErrorBox error={a.error} />
        ) : (
          <>
            {a.data.items.map((x: Row, i: number) => (
              <details className="record" key={i}>
                <summary>
                  {x.action}
                  <span>
                    {x.actor} · {x.entity}
                  </span>
                  <small>{new Date(x.timestamp).toLocaleString()}</small>
                </summary>
                <Json v={x.details} />
              </details>
            ))}
            <Pages page={page} total={a.data.total} size={15} set={set} />
          </>
        )}
      </Panel>
    </>
  );
}
export function Operations() {
  const o = useData("/observability"),
    [tab, set] = useState("traces"),
    [editing, edit] = useState(false),
    s = useSave();
  return (
    <>
      <Title title="System Observability">
        <a
          className="button"
          target="_blank"
          rel="noreferrer"
          href={base + "/metrics"}
        >
          Prometheus metrics
        </a>
        <button onClick={() => o.refetch()}>Refresh</button>
      </Title>
      {o.isLoading ? (
        <Loading />
      ) : o.error ? (
        <ErrorBox error={o.error} />
      ) : (
        <>
          <div className="grid two">
            <Panel
              title="Application health"
              action={<button onClick={() => edit(!editing)}>Settings</button>}
            >
              <div className="form">
                {s.feedback}
                {editing && (
                  <form
                    className="form"
                    onSubmit={async (e) => {
                      e.preventDefault();
                      const f = new FormData(e.currentTarget);
                      if (
                        await s.save(
                          () =>
                            post(
                              "/system/settings",
                              {
                                max_upload_mb: Number(f.get("size")),
                                session_minutes: Number(f.get("minutes")),
                                reason: f.get("reason"),
                              },
                              "PUT",
                            ),
                          "Settings saved.",
                        )
                      )
                        edit(false);
                    }}
                  >
                    <Field name="Maximum PDF size (MiB)">
                      <input
                        type="number"
                        name="size"
                        required
                        min={1}
                        max={100}
                        defaultValue={o.data.max_upload_mb}
                      />
                    </Field>
                    <Field name="Session lifetime (minutes)">
                      <input
                        type="number"
                        name="minutes"
                        required
                        min={1}
                        max={1440}
                        defaultValue={o.data.session_minutes}
                      />
                    </Field>
                    <Field name="Change reason">
                      <input name="reason" required minLength={3} />
                    </Field>
                    <button disabled={s.busy}>Save settings</button>
                  </form>
                )}
                <Badge v={o.data.health.status} />
                <dl>
                  {[
                    "provider",
                    "storage",
                    "processor",
                    "max_upload_mb",
                    "session_minutes",
                  ].map((k) => (
                    <div key={k}>
                      <dt>{k.replaceAll("_", " ")}</dt>
                      <dd>{o.data[k]}</dd>
                    </div>
                  ))}
                </dl>
              </div>
            </Panel>
            <Panel title="Operational metrics">
              <div className="form">
                {Object.entries(o.data.summary || {}).map(([k, v]) => (
                  <div className="listrow" key={k}>
                    {k.replaceAll("_", " ")}
                    <b>{String(v)}</b>
                  </div>
                ))}
              </div>
            </Panel>
          </div>
          <Panel
            title="Recent activity"
            action={
              <select
                aria-label="Activity type"
                value={tab}
                onChange={(e) => set(e.target.value)}
              >
                <option value="traces">OpenTelemetry spans</option>
                <option value="logs">JSON logs</option>
              </select>
            }
          >
            {o.data[tab].map((x: Row, i: number) => (
              <details className="record" key={i}>
                <summary>
                  {x.span || x.step}
                  <small>
                    {x.duration_ms ?? "—"} ms ·{" "}
                    {new Date(x.timestamp).toLocaleTimeString()}
                  </small>
                </summary>
                <Json v={x} />
              </details>
            ))}
          </Panel>
        </>
      )}
    </>
  );
}
export function Users() {
  const users = useData("/users"),
    roles = useData("/roles"),
    [d, set] = useState<Row | null>(null),
    s = useSave();
  return (
    <>
      <Title title="User and Role Management">
        <button
          className="primary"
          onClick={() =>
            set({
              username: "",
              role: "Cinema Manager",
              properties: "",
              password: "",
              active: true,
            })
          }
        >
          <Plus size={16} />
          Add user
        </button>
      </Title>
      {s.feedback}
      {d && (
        <Panel title="User access">
          <form
            className="form formgrid"
            onSubmit={async (e) => {
              e.preventDefault();
              if (
                await s.save(
                  () =>
                    post(
                      "/users/" + encodeURIComponent(d.username),
                      {
                        role: d.role,
                        password: d.password || null,
                        active: d.active,
                        properties: d.properties
                          .split(",")
                          .map((x: string) => x.trim())
                          .filter(Boolean),
                      },
                      "PUT",
                    ),
                  "User access saved.",
                )
              )
                set(null);
            }}
          >
            {["username", "properties", "password"].map((k) => (
              <Field
                name={
                  k === "properties"
                    ? "Assigned property codes (comma separated)"
                    : k === "password"
                      ? "New password"
                      : k
                }
                key={k}
              >
                <input
                  required={
                    k === "username" || (k === "password" && !d.existing)
                  }
                  type={k === "password" ? "password" : "text"}
                  autoComplete="off"
                  disabled={k === "username" && d.existing}
                  value={d[k] || ""}
                  onChange={(e) => set({ ...d, [k]: e.target.value })}
                />
              </Field>
            ))}
            <Field name="Role">
              <select
                value={d.role}
                onChange={(e) => set({ ...d, role: e.target.value })}
              >
                {Object.keys(roles.data || {}).map((x) => (
                  <option key={x}>{x}</option>
                ))}
              </select>
            </Field>
            <label className="check">
              <input
                type="checkbox"
                checked={d.active}
                onChange={(e) => set({ ...d, active: e.target.checked })}
              />{" "}
              Active
            </label>
            <div className="inline">
              <button disabled={s.busy}>Save access</button>
              <button type="button" onClick={() => set(null)}>
                Cancel
              </button>
            </div>
          </form>
        </Panel>
      )}
      <Panel title="Application users">
        {users.isLoading ? (
          <Loading />
        ) : users.error ? (
          <ErrorBox error={users.error} />
        ) : (
          users.data.map((u: Row) => (
            <div className="listrow" key={u.username}>
              <div>
                <strong>{u.username}</strong>
                <small>
                  {u.role} · {u.active ? "Active" : "Disabled"}
                </small>
              </div>
              <button
                onClick={() =>
                  set({
                    ...u,
                    properties: u.properties.join(", "),
                    existing: true,
                  })
                }
              >
                Edit access
              </button>
            </div>
          ))
        )}
      </Panel>
      <Panel title="Permission matrix">
        {Object.entries<string[]>(roles.data || {}).map(([k, v]) => (
          <div className="listrow" key={k}>
            <strong>{k}</strong>
            <span>{v.join(" · ")}</span>
          </div>
        ))}
      </Panel>
    </>
  );
}
