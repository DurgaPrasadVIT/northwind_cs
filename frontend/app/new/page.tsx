"use client";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, Employee } from "../lib/api";

function StepCard({
  step,
  title,
  desc,
  children,
}: {
  step: number;
  title: string;
  desc?: string;
  children: React.ReactNode;
}) {
  return (
    <section className="card card-pad-lg flex flex-col gap-4">
      <div className="flex items-center gap-3">
        <span className="grid h-7 w-7 flex-none place-items-center rounded-full border border-line bg-surface-2 text-xs font-semibold text-muted">
          {step}
        </span>
        <div>
          <h2>{title}</h2>
          {desc && <p className="text-sm text-muted">{desc}</p>}
        </div>
      </div>
      {children}
    </section>
  );
}

export default function NewSubmission() {
  const router = useRouter();
  const [employees, setEmployees] = useState<Employee[]>([]);
  const [mode, setMode] = useState<"existing" | "new">("existing");
  const [empId, setEmpId] = useState("");
  const [newEmp, setNewEmp] = useState({ id: "", name: "", grade: 5, department: "", title: "", manager_id: "", home_base: "" });
  const [trip, setTrip] = useState({ trip_purpose: "", trip_start: "", trip_end: "" });
  const [files, setFiles] = useState<FileList | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  useEffect(() => {
    api.employees().then((e) => { setEmployees(e); if (e[0]) setEmpId(e[0].id); }).catch((e) => setErr(String(e)));
  }, []);

  async function submit() {
    setBusy(true); setErr("");
    try {
      let employee_id = empId;
      if (mode === "new") {
        await api.createEmployee(newEmp);
        employee_id = newEmp.id;
      }
      const sub = await api.createSubmission({ employee_id, ...trip });
      if (files && files.length) await api.uploadReceipts(sub.id, files);
      router.push(`/submissions/${sub.id}`);
    } catch (e) {
      setErr(String(e));
      setBusy(false);
    }
  }

  const fileCount = files?.length ?? 0;

  return (
    <div className="mx-auto flex max-w-2xl flex-col gap-6">
      <div>
        <h1>New submission</h1>
        <p className="mt-1 text-muted">
          Upload receipts and run an AI policy pre-review before it reaches a human reviewer.
        </p>
      </div>

      {err && <div className="card border-danger/40 text-danger">{err}</div>}

      <StepCard step={1} title="Employee">
        <div className="inline-flex rounded-lg border border-line bg-surface-2 p-1 text-sm">
          {(["existing", "new"] as const).map((m) => (
            <button
              key={m}
              type="button"
              onClick={() => setMode(m)}
              className={`rounded-md px-3 py-1.5 font-medium transition ${
                mode === m ? "bg-brand text-brand-fg" : "text-muted hover:text-foreground"
              }`}
            >
              {m === "existing" ? "Existing" : "Create new"}
            </button>
          ))}
        </div>

        {mode === "existing" ? (
          <select value={empId} onChange={(e) => setEmpId(e.target.value)} className="field">
            {employees.map((e) => (
              <option key={e.id} value={e.id}>
                {e.name}, grade {e.grade}, {e.department} ({e.id})
              </option>
            ))}
          </select>
        ) : (
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <input className="field" placeholder="Employee ID" value={newEmp.id} onChange={(e) => setNewEmp({ ...newEmp, id: e.target.value })} />
            <input className="field" placeholder="Name" value={newEmp.name} onChange={(e) => setNewEmp({ ...newEmp, name: e.target.value })} />
            <input className="field" type="number" placeholder="Grade" value={newEmp.grade} onChange={(e) => setNewEmp({ ...newEmp, grade: Number(e.target.value) })} />
            <input className="field" placeholder="Department" value={newEmp.department} onChange={(e) => setNewEmp({ ...newEmp, department: e.target.value })} />
          </div>
        )}
      </StepCard>

      <StepCard step={2} title="Trip context">
        <div className="flex flex-col gap-1.5">
          <label className="label">Purpose</label>
          <input
            className="field"
            placeholder="e.g. Client visit, Acme Corp, Berlin"
            value={trip.trip_purpose}
            onChange={(e) => setTrip({ ...trip, trip_purpose: e.target.value })}
          />
        </div>
        <div className="grid grid-cols-2 gap-3">
          <div className="flex flex-col gap-1.5">
            <label className="label">Start date</label>
            <input className="field" type="date" value={trip.trip_start} onChange={(e) => setTrip({ ...trip, trip_start: e.target.value })} />
          </div>
          <div className="flex flex-col gap-1.5">
            <label className="label">End date</label>
            <input className="field" type="date" value={trip.trip_end} onChange={(e) => setTrip({ ...trip, trip_end: e.target.value })} />
          </div>
        </div>
      </StepCard>

      <StepCard
        step={3}
        title="Receipts"
        desc="PDF, image (jpg/png), or text. Each receipt becomes one line item."
      >
        <label className="flex cursor-pointer flex-col items-center justify-center gap-2 rounded-xl border border-dashed border-line-strong bg-surface-2 px-4 py-8 text-center transition hover:border-brand hover:bg-brand-soft/40">
          <span className="text-2xl">📎</span>
          <span className="text-sm font-medium text-foreground">
            {fileCount > 0 ? `${fileCount} file${fileCount > 1 ? "s" : ""} selected` : "Click to upload receipts"}
          </span>
          <span className="text-xs text-subtle">.pdf, .png, .jpg, .jpeg, .txt</span>
          <input
            type="file"
            multiple
            accept=".pdf,.png,.jpg,.jpeg,.txt"
            onChange={(e) => setFiles(e.target.files)}
            className="hidden"
          />
        </label>
        {files && fileCount > 0 && (
          <ul className="flex flex-col gap-1 text-sm text-muted">
            {Array.from(files).map((f, i) => (
              <li key={i} className="flex items-center gap-2">
                <span className="h-1.5 w-1.5 rounded-full bg-brand" />
                {f.name}
              </li>
            ))}
          </ul>
        )}
      </StepCard>

      <div className="sticky bottom-4 flex items-center gap-3 rounded-xl border border-line bg-surface/90 p-3 backdrop-blur">
        <button className="btn btn-primary" disabled={busy} onClick={submit}>
          {busy ? "Processing receipts…" : "Create & pre-review"}
        </button>
        <span className="text-xs text-muted">
          Extraction + policy review runs on upload; this may take a moment.
        </span>
      </div>
    </div>
  );
}
