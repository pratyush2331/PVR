import { useState } from "react";
import {
  useNavigate,
  useParams,
  useSearchParams,
  Link,
} from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import {
  FileUp,
  UploadCloud,
  FileText,
  ArrowLeft,
  ArrowUpRight,
  CheckCircle2,
} from "lucide-react";
import {
  useData,
  base,
  categories,
  percent,
  post,
  dateText,
  type Identity,
} from "./api";
import { Title, Panel, Field, ErrorBox, Loading, Badge, Empty } from "./ui";
const schema = z.object({
  property: z.string().min(1, "Choose a property."),
  category: z.string().min(1, "Choose a category."),
  file: z
    .custom<FileList>((f) => !!(f as FileList)?.length, "Choose a PDF.")
    .refine(
      (f) => !f?.length || f[0].name.toLowerCase().endsWith(".pdf"),
      "Choose a PDF file.",
    ),
  synthetic: z.boolean().optional(),
});
export function Upload() {
  const [params] = useSearchParams(),
    nav = useNavigate(),
    qc = useQueryClient(),
    props = useData("/properties");
  const [error, setError] = useState(""),
    [progress, setProgress] = useState<number | null>(null);
  const {
    register,
    handleSubmit,
    watch,
    formState: { errors },
  } = useForm<z.infer<typeof schema>>({
    resolver: zodResolver(schema),
    defaultValues: {
      property: params.get("property") || "",
      category: params.get("category") || "",
    },
  });
  const filename = watch("file")?.[0]?.name;
  function send(v: z.infer<typeof schema>) {
    setError("");
    setProgress(0);
    const form = new FormData();
    form.append("property", v.property);
    form.append("category", v.category);
    form.append("file", v.file[0]);
    form.append("synthetic", String(!!v.synthetic));
    if (params.get("case")) form.append("case_id", params.get("case")!);
    const xhr = new XMLHttpRequest();
    xhr.open("POST", base + "/documents");
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable)
        setProgress(Math.round((100 * e.loaded) / e.total));
    };
    xhr.onerror = () => {
      setError("Connection lost. Check the case register before retrying.");
      setProgress(null);
    };
    xhr.onload = () => {
      let data;
      try {
        data = JSON.parse(xhr.responseText);
      } catch {
        data = { detail: "Upload failed." };
      }
      if (xhr.status >= 200 && xhr.status < 300) {
        qc.invalidateQueries();
        nav("/case/" + data.id);
      } else {
        setError(data.detail || "Upload failed.");
        setProgress(null);
      }
    };
    xhr.send(form);
  }
  return (
    <>
      <Title
        title={
          params.has("case") ? "Re-upload Certificate" : "Upload Certificate"
        }
        sub="Declare the premises and certificate category before verification."
      />
      <div className="grid wide">
        <Panel title="Certificate submission">
          <form className="form" onSubmit={handleSubmit(send)}>
            <Field name="Cinema property">
              <select {...register("property")}>
                <option value="">Select property</option>
                {props.data?.map((p: any) => (
                  <option key={p.code} value={p.code}>
                    {p.name} · {p.code}
                  </option>
                ))}
              </select>
            </Field>
            {props.error && <ErrorBox error={props.error} />}
            <Field name="Compliance category">
              <select {...register("category")}>
                <option value="">Select category</option>
                {Object.entries(categories).map(([k, v]) => (
                  <option value={k} key={k}>
                    {v}
                  </option>
                ))}
              </select>
            </Field>
            <label className="drop">
              <UploadCloud size={34} />
              <strong>{filename || "Select a certificate PDF"}</strong>
              <span>Original certificate, including annexures</span>
              <input
                type="file"
                accept="application/pdf,.pdf"
                {...register("file")}
              />
            </label>
            <label className="check">
              <input type="checkbox" {...register("synthetic")} /> Synthetic
              demonstration document
            </label>
            {Object.values(errors).map((e, i) => (
              <ErrorBox key={i} error={e.message} />
            ))}
            {error && <ErrorBox error={error} />}
            <button className="primary" disabled={progress !== null}>
              <FileUp size={16} />
              Submit for verification
            </button>
            {progress !== null && (
              <div role="status">
                <progress max="100" value={progress} />
                {progress < 100
                  ? "Uploading " + progress + "%"
                  : "Processing certificate and recording the gate results…"}
              </div>
            )}
          </form>
        </Panel>
        <Panel title="Verification sequence">
          <ol className="sequence">
            {[
              "Inspect PDF integrity and legibility",
              "Classify and compare category",
              "Extract certificate attributes",
              "Match the registered property",
            ].map((v) => (
              <li key={v}>{v}</li>
            ))}
          </ol>
        </Panel>
      </div>
    </>
  );
}
export function Workbench({ user }: { user: Identity }) {
  const { id } = useParams(),
    [run, setRun] = useState(""),
    [page, setPage] = useState(1),
    [field, setField] = useState(""),
    [unavailable, setUnavailable] = useState(""),
    [action, setAction] = useState(""),
    [reason, setReason] = useState(""),
    [err, setErr] = useState(""),
    [busy, setBusy] = useState(false),
    qc = useQueryClient();
  const data = useData("/cases/" + id + (run ? "?run=" + run : "")),
    c = data.data;
  async function act(retry = false) {
    setBusy(true);
    setErr("");
    try {
      await post(
        "/cases/" + id + (retry ? "/retry" : "/reviews"),
        retry ? {} : { action, reason, run: c.run, previous: c.status },
      );
      setRun("");
      setAction("");
      setReason("");
      await qc.invalidateQueries();
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  if (data.isLoading) return <Loading />;
  if (data.error) return <ErrorBox error={data.error} retry={data.refetch} />;
  const source = base + "/cases/" + id + "/source?run=" + c.selected_run;
  const pages =
    c.steps.find((s: any) => s.step === "intake")?.details?.metrics?.pages || 1;
  const preview =
    base +
    "/cases/" +
    id +
    "/preview?" +
    new URLSearchParams({ run: c.selected_run, page: String(page), field });
  const gates = [
    ["Legibility", ["intake"]],
    ["Category", ["classification", "conformance"]],
    ["Extraction", ["extraction"]],
    ["Property", ["normalization", "property_match"]],
  ] as const;
  const current = c.selected_run === c.run;
  return (
    <>
      <Link className="back" to="/cases">
        <ArrowLeft size={15} /> Case register
      </Link>
      <Title
        title="Validation Workbench"
        sub={c.id + " · " + c.property_name + " · " + c.quarter}
      >
        <Badge v={c.status} />
      </Title>
      <div className="filters">
        <FileText size={16} />
        <strong>{categories[c.selected_category]}</strong>
        <span>{c.property}</span>
        <select
          aria-label="Submission history"
          value={c.selected_run}
          onChange={(e) => {
            setRun(e.target.value);
            setPage(1);
          }}
        >
          {c.runs.map((v: any) => (
            <option key={v.id} value={v.id}>
              {dateText(v.created)} · {v.status} · {v.id.slice(0, 8)}
            </option>
          ))}
        </select>
        {c.synthetic && <span className="caption">Synthetic case</span>}
      </div>
      <div className="gate-strip">
        {gates.map(([name, steps], i) => {
          const results = c.steps.filter((s: any) =>
            (steps as readonly string[]).includes(s.step),
          );
          const last = results.at(-1);
          return (
            <div
              key={name}
              className={last?.state === "Fail" ? "gate-fail" : ""}
            >
              <small>
                GATE {i + 1} · {name.toUpperCase()}
              </small>
              <Badge v={last?.state || "Pending"} />
              <span>
                {last
                  ? last.step.replaceAll("_", " ")
                  : "Awaiting earlier gate"}
              </span>
            </div>
          );
        })}
      </div>
      <div className="grid two">
        <Panel
          title="Source certificate"
          action={
            <a target="_blank" rel="noreferrer" href={source}>
              Open PDF <ArrowUpRight size={14} />
            </a>
          }
        >
          <div className="preview">
            {unavailable === preview ? (
              <Empty message="This source page cannot be previewed." />
            ) : (
              <img
                title="Original certificate"
                alt={"Source certificate, page " + page}
                src={preview}
                onError={() => setUnavailable(preview)}
              />
            )}
          </div>
          <div className="pager">
            <span>
              Page {page} of {pages}
            </span>
            <button
              disabled={page <= 1}
              onClick={() => {
                setPage(page - 1);
                setField("");
              }}
            >
              Previous
            </button>
            <button
              disabled={page >= pages}
              onClick={() => {
                setPage(page + 1);
                setField("");
              }}
            >
              Next
            </button>
          </div>
        </Panel>
        <Panel title="Extracted attributes">
          {Object.keys(c.fields).length ? (
            <div className="fields">
              {Object.entries<any>(c.fields).map(([k, f]) => (
                <details key={k}>
                  <summary>
                    <span>{c.snapshot.fields[k]}</span>
                    <strong>{f.value || f.state}</strong>
                    <small>{percent(f.confidence)}</small>
                  </summary>
                  {f.evidence ? (
                    <div>
                      <button
                        onClick={() => {
                          setPage(f.evidence.page_number);
                          setField(k);
                        }}
                      >
                        View page {f.evidence.page_number}
                      </button>{" "}
                      <q>{f.evidence.source_text}</q>
                      <small>
                        Bounding box ·{" "}
                        {f.evidence.bounding_box
                          ?.map((n: number) => Math.round(n))
                          .join(", ") || "Unavailable"}
                      </small>
                    </div>
                  ) : (
                    <p>{f.state}</p>
                  )}
                </details>
              ))}
            </div>
          ) : (
            <Empty message="Extraction was not reached in this run." />
          )}
        </Panel>
      </div>
      <Panel
        title="Property matching"
        action={c.match && <Badge v={c.match.verdict} />}
      >
        {c.match ? (
          <>
            <div className="matchline">
              Score <b>{percent(c.match.score)}</b> Threshold{" "}
              <b>{percent(c.match.threshold)}</b> Registry{" "}
              <b>v{c.match.registry_version}</b>
            </div>
            <div className="scroll">
              <table>
                <thead>
                  <tr>
                    {[
                      "Attribute",
                      "Extracted value",
                      "Registry value",
                      "Weight",
                      "Similarity",
                    ].map((h) => (
                      <th key={h}>{h}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {Object.entries<any>(c.match.comparison).map(([k, v]) => (
                    <tr key={k}>
                      <td>{k.replace("_", " / ")}</td>
                      <td>{v.extracted || "—"}</td>
                      <td>{v.registry}</td>
                      <td>{percent(v.weight)}</td>
                      <td>{percent(c.match.attribute_scores[k])}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        ) : (
          <Empty message="No property comparison for this run." />
        )}
      </Panel>
      <div className="grid two">
        <Panel title="Outcome and review">
          <div className="form">
            <div className="inline">
              <Badge v={c.outcome.status} />
              <strong>{c.outcome.reason}</strong>
            </div>
            <p>{c.outcome.message}</p>
            <dl>
              <dt>Validity</dt>
              <dd>{current ? c.validity : dateText(c.outcome.until)}</dd>
              <dt>Declared / detected</dt>
              <dd>
                {categories[c.selected_category]} /{" "}
                {categories[c.outcome.classification?.certificate_type] || "—"}
              </dd>
              <dt>Model</dt>
              <dd>{c.snapshot.model}</dd>
              <dt>Prompts</dt>
              <dd>{c.snapshot.prompts.join(", ")}</dd>
              <dt>Configuration release</dt>
              <dd>{c.snapshot.release}</dd>
            </dl>
            {current && user.permissions.includes("review") && (
              <>
                <Field name="Reviewer action">
                  <select
                    value={action}
                    onChange={(e) => setAction(e.target.value)}
                  >
                    <option value="">Select decision</option>
                    {["Approve", "Reject", "Override", "Return"].map((a) => (
                      <option key={a}>{a}</option>
                    ))}
                  </select>
                </Field>
                {action && (
                  <>
                    <Field name="Decision reason">
                      <textarea
                        value={reason}
                        onChange={(e) => setReason(e.target.value)}
                        required
                      />
                    </Field>
                    <button
                      className="primary"
                      disabled={busy || reason.trim().length < 3}
                      onClick={() => act()}
                    >
                      <CheckCircle2 size={16} />
                      Record {action.toLowerCase()}
                    </button>
                  </>
                )}
              </>
            )}
            {current &&
              user.permissions.includes("submit") &&
              [
                "Rejected",
                "Manual review",
                "Returned",
                "Processing error",
              ].includes(c.status) && (
                <Link
                  className="button"
                  to={
                    "/upload?" +
                    new URLSearchParams({
                      case: c.id,
                      property: c.property,
                      category: c.category,
                    })
                  }
                >
                  Re-upload corrected certificate
                </Link>
              )}
            {current &&
              ["Processing error", "Processing"].includes(c.status) && (
                <button disabled={busy} onClick={() => act(true)}>
                  Retry processing
                </button>
              )}
            {err && <ErrorBox error={err} />}
          </div>
        </Panel>
        <Panel title="Case history">
          <ol className="timeline">
            {[...c.audit].reverse().map((a: any, i) => (
              <li key={i}>
                <strong>{a.action}</strong>
                <small>
                  {new Date(a.at).toLocaleString()} · {a.actor}
                </small>
                {(a.details.reason || a.details.decision?.reason) && (
                  <p>{a.details.reason || a.details.decision.reason}</p>
                )}
              </li>
            ))}
          </ol>
        </Panel>
      </div>
      <Panel title="Processing evidence">
        {c.steps.map((s: any) => (
          <details className="record" key={s.step}>
            <summary>
              {s.step.replaceAll("_", " ")} <Badge v={s.state} />{" "}
              <small>{s.duration_ms} ms</small>
            </summary>
            <pre>{JSON.stringify(s.details, null, 2)}</pre>
          </details>
        ))}
      </Panel>
    </>
  );
}
