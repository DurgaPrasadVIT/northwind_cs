"use client";
import { use, useEffect, useState } from "react";
import Link from "next/link";
import { api, LineItem, SubmissionDetail } from "../../lib/api";
import { StatusBadge } from "../../components/StatusBadge";

const STATUSES = ["compliant", "flagged", "rejected", "needs_info"];

function ConfidenceBar({ value }: { value: number }) {
  const pct = Math.round(value * 100);
  const tone = pct >= 75 ? "bg-success" : pct >= 50 ? "bg-warning" : "bg-danger";
  return (
    <div className="flex items-center gap-2">
      <span className="label">confidence</span>
      <div className="h-1.5 w-28 overflow-hidden rounded-full bg-surface-3">
        <div className={`h-full rounded-full ${tone}`} style={{ width: `${pct}%` }} />
      </div>
      <span className="text-xs tabular-nums text-muted">{pct}%</span>
    </div>
  );
}

function ItemCard({ item, onOverride }: { item: LineItem; onOverride: () => void }) {
  const [open, setOpen] = useState(false);
  const [newStatus, setNewStatus] = useState(item.effective_status);
  const [comment, setComment] = useState("");
  const [busy, setBusy] = useState(false);
  const v = item.verdict;

  async function save() {
    setBusy(true);
    try {
      await api.override(item.id, { new_status: newStatus, comment });
      setOpen(false); setComment(""); onOverride();
    } finally { setBusy(false); }
  }

  return (
    <div className={`card rail rail-${item.effective_status} flex flex-col gap-3`}>
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <strong className="text-foreground">{item.merchant || item.source_filename}</strong>
        <span className="badge badge-neutral">{item.category}</span>
        <span className="flex-1" />
        {item.amount != null && (
          <span className="tabular-nums font-medium text-foreground">
            {item.amount.toLocaleString()} {item.currency}
          </span>
        )}
        <StatusBadge status={item.effective_status} />
      </div>

      <div className="text-xs text-subtle">
        {item.source_filename}
        {item.item_date ? ` · ${item.item_date}` : ""}
        {item.overrides.length > 0 && " · overridden"}
      </div>

      {v && (
        <div className="flex flex-col gap-3 border-t border-line pt-3">
          <p className="text-foreground">{v.reasoning}</p>
          <ConfidenceBar value={v.confidence} />
          {v.citations.map((c, i) => (
            <div className="quote" key={i}>
              <span className="font-semibold text-foreground">
                {c.doc_id} §{c.section}
              </span>{" "}
              "{c.quote}"
            </div>
          ))}
          {v.citations.length === 0 && (
            <div className="rounded-md border border-warning/30 bg-warning/10 px-3 py-2 text-xs text-warning">
              No grounded citation, needs human review.
            </div>
          )}
        </div>
      )}

      {item.overrides.length > 0 && (
        <div className="flex flex-col gap-1.5 border-t border-line pt-3">
          {item.overrides.map((o, i) => (
            <div className="text-xs text-muted" key={i}>
              <span className="text-subtle">↳</span> {o.reviewer} set{" "}
              <strong className="text-foreground">{o.new_status}</strong>: {o.comment}{" "}
              <span className="text-subtle">({new Date(o.created_at).toLocaleString()})</span>
            </div>
          ))}
        </div>
      )}

      {open ? (
        <div className="flex flex-col gap-2 border-t border-line pt-3 sm:flex-row sm:items-center">
          <select value={newStatus} onChange={(e) => setNewStatus(e.target.value)} className="field w-auto">
            {STATUSES.map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
          <input
            className="field flex-1"
            placeholder="Reason for override (required, audited)"
            value={comment}
            onChange={(e) => setComment(e.target.value)}
          />
          <div className="flex gap-2">
            <button className="btn btn-primary btn-sm" disabled={busy || !comment} onClick={save}>
              Save
            </button>
            <button className="btn btn-sm" onClick={() => setOpen(false)}>Cancel</button>
          </div>
        </div>
      ) : (
        <div>
          <button className="btn btn-sm" onClick={() => setOpen(true)}>Override</button>
        </div>
      )}
    </div>
  );
}

export default function SubmissionPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const [data, setData] = useState<SubmissionDetail | null>(null);
  const [err, setErr] = useState("");

  const load = () => api.submission(Number(id)).then(setData).catch((e) => setErr(String(e)));
  useEffect(() => { load(); }, [id]);

  if (err) return <div className="card border-danger/40 text-danger">{err}</div>;
  if (!data) return <div className="text-muted">Loading…</div>;

  const counts = data.line_items.reduce<Record<string, number>>((acc, it) => {
    acc[it.effective_status] = (acc[it.effective_status] ?? 0) + 1;
    return acc;
  }, {});

  return (
    <div className="flex flex-col gap-6">
      <Link href="/" className="text-sm text-muted hover:text-foreground">
        ← Back to submissions
      </Link>

      <div className="card flex flex-col gap-3">
        <div className="flex flex-wrap items-center gap-3">
          <h1>Submission #{data.id}</h1>
          <span className="flex-1" />
          <StatusBadge status={data.status} />
        </div>
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <strong className="text-foreground">{data.employee?.name}</strong>
          <span className="text-muted">
            grade {data.employee?.grade} · {data.employee?.department}
          </span>
        </div>
        <div className="text-sm text-muted">
          {data.trip_purpose} · {data.trip_start} <span className="text-subtle">→</span>{" "}
          {data.trip_end}
        </div>
        {Object.keys(counts).length > 0 && (
          <div className="flex flex-wrap gap-2 border-t border-line pt-3">
            {Object.entries(counts).map(([s, n]) => (
              <span key={s} className="flex items-center gap-1.5 text-xs text-muted">
                <StatusBadge status={s} />
                <span className="tabular-nums">×{n}</span>
              </span>
            ))}
          </div>
        )}
      </div>

      <div className="flex items-center gap-2">
        <h2>Line items</h2>
        <span className="badge badge-neutral">{data.line_items.length}</span>
      </div>

      <div className="flex flex-col gap-4">
        {data.line_items.map((it) => (
          <ItemCard key={it.id} item={it} onOverride={load} />
        ))}
      </div>
    </div>
  );
}
