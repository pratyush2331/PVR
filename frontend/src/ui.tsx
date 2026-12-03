import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import {
  ArrowUpRight,
  Inbox,
  RefreshCw,
  ChevronLeft,
  ChevronRight,
} from "lucide-react";
import * as Label from "@radix-ui/react-label";
import { categories, dateText, type CaseRow } from "./api";
export function Brand() {
  return (
    <div className="brand">
      <strong>
        PVR<span>INOX</span>
      </strong>
      <i />
      <b>ComplyIQ</b>
    </div>
  );
}
export function Field({
  name,
  children,
}: {
  name: string;
  children: ReactNode;
}) {
  return (
    <Label.Root className="field">
      <span>{name}</span>
      {children}
    </Label.Root>
  );
}
export function Panel({
  title,
  action,
  children,
  className = "",
}: {
  title: string;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={"panel " + className}>
      <header>
        <h2>{title}</h2>
        {action}
      </header>
      {children}
    </section>
  );
}
export function Title({
  title,
  sub,
  children,
}: {
  title: string;
  sub?: string;
  children?: ReactNode;
}) {
  return (
    <div className="title">
      <div>
        <h1>{title}</h1>
        {sub && <p>{sub}</p>}
      </div>
      <div className="actions">{children}</div>
    </div>
  );
}
export function Badge({ v }: { v: string }) {
  return (
    <span
      className={
        "badge " +
        (/Rejected|Expired|Fail|RC-BLANK|error/.test(v)
          ? "bad"
          : /review|Returned|Near|Held|RC-|PARTIAL/.test(v)
            ? "warn"
            : /Validated|Approved|Valid|Pass|MATCH|Online/.test(v)
              ? "good"
              : "neutral")
      }
    >
      <i />
      {v}
    </span>
  );
}
export function Empty({
  message = "No records match this selection.",
}: {
  message?: string;
}) {
  return (
    <div className="empty">
      <Inbox size={24} />
      {message}
    </div>
  );
}
export function Loading() {
  return (
    <div role="status" aria-label="Loading records" className="loading">
      <i />
      <i />
      <i />
    </div>
  );
}
export function ErrorBox({
  error,
  retry,
}: {
  error: unknown;
  retry?: () => void;
}) {
  return (
    <div role="alert" className="alert">
      {error instanceof Error ? error.message : String(error)}{" "}
      {retry && (
        <button onClick={retry}>
          <RefreshCw size={14} />
          Retry
        </button>
      )}
    </div>
  );
}
export function Pages({
  page,
  total,
  size,
  set,
}: {
  page: number;
  total: number;
  size: number;
  set: (p: number) => void;
}) {
  return (
    <div className="pager">
      <span>
        {total ? (page - 1) * size + 1 + "–" + Math.min(page * size, total) : 0}{" "}
        of {total}
      </span>
      <button
        aria-label="Previous page"
        disabled={page <= 1}
        onClick={() => set(page - 1)}
      >
        <ChevronLeft size={15} />
      </button>
      <button
        aria-label="Next page"
        disabled={page * size >= total}
        onClick={() => set(page + 1)}
      >
        <ChevronRight size={15} />
      </button>
    </div>
  );
}
export function CaseTable({
  rows,
  compact = false,
}: {
  rows: CaseRow[];
  compact?: boolean;
}) {
  return rows.length ? (
    <div className="scroll">
      <table>
        <thead>
          <tr>
            <th>Case / property</th>
            <th>Category</th>
            {!compact && <th>Certificate no.</th>}
            <th>Valid until</th>
            <th>Status</th>
            {!compact && (
              <>
                <th>Reason</th>
                <th>Submitted</th>
                <th>Updated</th>
              </>
            )}
            <th>
              <span className="sr-only">Open case</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {rows.map((c) => (
            <tr key={c.id}>
              <td>
                <Link to={"/case/" + c.id}>{c.property_name}</Link>
                <small>
                  {c.id}
                  {c.synthetic ? " · Demo" : ""}
                </small>
              </td>
              <td>{categories[c.category]}</td>
              {!compact && <td>{c.number || "—"}</td>}
              <td>
                {dateText(c.until)}
                {c.until && <small>{c.validity}</small>}
              </td>
              <td>
                <Badge v={c.status} />
              </td>
              {!compact && (
                <>
                  <td>{c.reason || "—"}</td>
                  <td>{dateText(c.created)}</td>
                  <td>{dateText(c.updated)}</td>
                </>
              )}
              <td>
                <Link aria-label={"Inspect " + c.id} to={"/case/" + c.id}>
                  <ArrowUpRight size={16} />
                </Link>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  ) : (
    <Empty />
  );
}
