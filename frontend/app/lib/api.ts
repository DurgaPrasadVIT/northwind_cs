// Thin typed client for the FastAPI backend.
export const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE || "http://localhost:8000";

export type Employee = {
  id: string;
  name: string;
  grade: number;
  title: string;
  department: string;
  manager_id: string;
  home_base: string;
};

export type Citation = { doc_id: string; section: string; quote: string };

export type Verdict = {
  status: "compliant" | "flagged" | "rejected" | "needs_info";
  reasoning: string;
  confidence: number;
  citations: Citation[];
  model: string;
} | null;

export type LineItem = {
  id: number;
  source_filename: string;
  category: string;
  merchant: string;
  amount: number | null;
  currency: string;
  item_date: string | null;
  extraction: Record<string, unknown>;
  verdict: Verdict;
  overrides: { reviewer: string; new_status: string; comment: string; created_at: string }[];
  effective_status: string;
};

export type SubmissionDetail = {
  id: number;
  employee: Employee | null;
  trip_purpose: string;
  trip_start: string | null;
  trip_end: string | null;
  status: string;
  created_at: string;
  line_items: LineItem[];
};

export type SubmissionRow = {
  id: number;
  employee_id: string;
  employee_name: string;
  trip_purpose: string;
  trip_start: string | null;
  trip_end: string | null;
  status: string;
  created_at: string;
  line_item_count: number;
};

async function j<T>(res: Response): Promise<T> {
  if (!res.ok) throw new Error(`${res.status}: ${await res.text()}`);
  return res.json() as Promise<T>;
}

export const api = {
  employees: () => fetch(`${API_BASE}/employees`).then(j<Employee[]>),
  createEmployee: (e: Partial<Employee>) =>
    fetch(`${API_BASE}/employees`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(e),
    }).then(j<Employee>),
  submissions: (q: { employee_id?: string; status?: string } = {}) => {
    const p = new URLSearchParams(q as Record<string, string>);
    return fetch(`${API_BASE}/submissions?${p}`).then(j<SubmissionRow[]>);
  },
  submission: (id: number) =>
    fetch(`${API_BASE}/submissions/${id}`).then(j<SubmissionDetail>),
  createSubmission: (body: {
    employee_id: string;
    trip_purpose: string;
    trip_start?: string;
    trip_end?: string;
  }) =>
    fetch(`${API_BASE}/submissions`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }).then(j<{ id: number }>),
  uploadReceipts: (id: number, files: FileList) => {
    const fd = new FormData();
    Array.from(files).forEach((f) => fd.append("files", f));
    return fetch(`${API_BASE}/submissions/${id}/receipts`, {
      method: "POST",
      body: fd,
    }).then(j<{ submission_id: number; line_item_ids: number[] }>);
  },
  override: (lineItemId: number, body: { new_status: string; comment: string; reviewer?: string }) =>
    fetch(`${API_BASE}/submissions/line-items/${lineItemId}/override`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }).then(j),
  ask: (question: string) =>
    fetch(`${API_BASE}/qa`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question }),
    }).then(j<{ answer: string; refused: boolean; citations: Citation[] }>),

  // Streams a grounded answer over SSE. `on` callbacks fire as events arrive.
  askStream: async (
    question: string,
    on: {
      meta?: (refused: boolean) => void;
      delta?: (text: string) => void;
      citations?: (citations: Citation[]) => void;
      error?: (message: string) => void;
    },
    signal?: AbortSignal,
  ) => {
    const res = await fetch(`${API_BASE}/qa/stream`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question }),
      signal,
    });
    if (!res.ok || !res.body) throw new Error(`${res.status}: ${await res.text()}`);

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";

    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      // SSE frames are separated by a blank line.
      const frames = buffer.split("\n\n");
      buffer = frames.pop() ?? "";
      for (const frame of frames) {
        const line = frame.split("\n").find((l) => l.startsWith("data:"));
        if (!line) continue;
        const evt = JSON.parse(line.slice(5).trim());
        switch (evt.type) {
          case "meta":
            on.meta?.(evt.refused);
            break;
          case "delta":
            on.delta?.(evt.text);
            break;
          case "citations":
            on.citations?.(evt.citations);
            break;
          case "error":
            on.error?.(evt.message);
            break;
        }
      }
    }
  },
};
