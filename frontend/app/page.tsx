"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { api, SubmissionRow } from "./lib/api";
import { StatusBadge } from "./components/StatusBadge";

export default function Home() {
  const [rows, setRows] = useState<SubmissionRow[]>([]);
  const [status, setStatus] = useState("");
  const [err, setErr] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    api
      .submissions(status ? { status } : {})
      .then(setRows)
      .catch((e) => setErr(String(e)))
      .finally(() => setLoading(false));
  }, [status]);

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1>Submissions</h1>
          <p className="mt-1 text-muted">
            Expense reports queued for finance pre-review.
          </p>
        </div>
        <div className="flex items-center gap-3">
          <select
            value={status}
            onChange={(e) => setStatus(e.target.value)}
            className="field w-auto"
          >
            <option value="">All statuses</option>
            <option value="processing">Processing</option>
            <option value="reviewed">Reviewed</option>
          </select>
          <Link href="/new" className="btn btn-primary">
            <span className="text-base leading-none">+</span> New submission
          </Link>
        </div>
      </div>

      {err && (
        <div className="card border-danger/40 text-danger">Backend error: {err}</div>
      )}

      <div className="card overflow-hidden p-0">
        <table className="table">
          <thead>
            <tr>
              <th className="w-12">#</th>
              <th>Employee</th>
              <th>Trip</th>
              <th>Dates</th>
              <th className="text-center">Items</th>
              <th>Status</th>
              <th>Created</th>
            </tr>
          </thead>
          <tbody>
            {!loading &&
              rows.map((r) => (
                <tr key={r.id} className="group">
                  <td>
                    <Link
                      href={`/submissions/${r.id}`}
                      className="font-medium text-brand hover:underline"
                    >
                      {r.id}
                    </Link>
                  </td>
                  <td>
                    <Link href={`/submissions/${r.id}`} className="block">
                      <div className="font-medium text-foreground group-hover:text-brand">
                        {r.employee_name}
                      </div>
                      <div className="text-xs text-subtle">{r.employee_id}</div>
                    </Link>
                  </td>
                  <td className="max-w-xs truncate">{r.trip_purpose}</td>
                  <td className="whitespace-nowrap text-muted">
                    {r.trip_start} <span className="text-subtle">→</span> {r.trip_end}
                  </td>
                  <td className="text-center tabular-nums">{r.line_item_count}</td>
                  <td>
                    <StatusBadge status={r.status} />
                  </td>
                  <td className="whitespace-nowrap text-muted">
                    {new Date(r.created_at).toLocaleString()}
                  </td>
                </tr>
              ))}
            {loading && (
              <tr>
                <td colSpan={7} className="py-10 text-center text-muted">
                  Loading submissions…
                </td>
              </tr>
            )}
            {!loading && rows.length === 0 && (
              <tr>
                <td colSpan={7} className="py-12 text-center">
                  <div className="text-foreground">No submissions yet</div>
                  <div className="mt-1 text-muted">
                    Create one to get started with pre-review.
                  </div>
                  <Link href="/new" className="btn btn-primary mt-4">
                    New submission
                  </Link>
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
