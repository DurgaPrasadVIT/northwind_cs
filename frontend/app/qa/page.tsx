"use client";
import { useEffect, useRef, useState } from "react";
import { api, Citation } from "../lib/api";

type Turn = {
  role: "user" | "assistant";
  text: string;
  refused?: boolean;
  citations?: Citation[];
  streaming?: boolean;
};

const SUGGESTIONS = [
  "What is the dinner cap for solo business travel?",
  "Are alcohol expenses reimbursable?",
  "What receipts are required for hotel stays?",
];

export default function QA() {
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);
  const [turns, setTurns] = useState<Turn[]>([]);
  const abortRef = useRef<AbortController | null>(null);
  const bottomRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [turns]);

  // Mutate the most recent assistant turn in place as stream events arrive.
  const patchLast = (patch: (t: Turn) => Turn) =>
    setTurns((prev) => {
      const next = [...prev];
      for (let i = next.length - 1; i >= 0; i--) {
        if (next[i].role === "assistant") {
          next[i] = patch(next[i]);
          break;
        }
      }
      return next;
    });

  async function ask(question = q) {
    if (!question.trim() || busy) return;
    setBusy(true);
    setQ("");
    setTurns((p) => [
      ...p,
      { role: "user", text: question },
      { role: "assistant", text: "", streaming: true, citations: [] },
    ]);

    const ctrl = new AbortController();
    abortRef.current = ctrl;
    try {
      await api.askStream(
        question,
        {
          meta: (refused) => patchLast((t) => ({ ...t, refused })),
          delta: (text) => patchLast((t) => ({ ...t, text: t.text + text })),
          citations: (citations) => patchLast((t) => ({ ...t, citations })),
          error: (message) =>
            patchLast((t) => ({ ...t, text: t.text || `Error: ${message}`, refused: true })),
        },
        ctrl.signal,
      );
    } catch (e) {
      if (!ctrl.signal.aborted)
        patchLast((t) => ({ ...t, text: t.text || String(e), refused: true }));
    } finally {
      patchLast((t) => ({ ...t, streaming: false }));
      setBusy(false);
      abortRef.current = null;
    }
  }

  function stop() {
    abortRef.current?.abort();
    patchLast((t) => ({ ...t, streaming: false }));
    setBusy(false);
  }

  return (
    <div className="mx-auto flex h-[calc(100vh-8rem)] max-w-3xl flex-col gap-4">
      <div className="flex-none">
        <h1>Policy Q&amp;A</h1>
        <p className="mt-1 text-muted">
          Grounded answers from the Northwind policy library only. Out-of-scope questions
          are declined rather than answered from general knowledge.
        </p>
      </div>

      {/* Conversation */}
      <div className="flex-1 overflow-y-auto pr-1">
        {turns.length === 0 ? (
          <div className="flex h-full flex-col items-center justify-center gap-4 text-center">
            <div className="grid h-12 w-12 place-items-center rounded-2xl bg-brand-soft text-xl">
              💬
            </div>
            <div>
              <div className="font-medium text-foreground">Ask about Northwind policy</div>
              <div className="text-sm text-muted">Answers are streamed and cite the source clause.</div>
            </div>
            <div className="flex flex-wrap justify-center gap-2">
              {SUGGESTIONS.map((s) => (
                <button key={s} type="button" onClick={() => ask(s)} className="btn btn-sm">
                  {s}
                </button>
              ))}
            </div>
          </div>
        ) : (
          <div className="flex flex-col gap-4">
            {turns.map((t, i) =>
              t.role === "user" ? (
                <div key={i} className="flex justify-end">
                  <div className="max-w-[80%] rounded-2xl rounded-br-sm bg-brand px-4 py-2 text-brand-fg">
                    {t.text}
                  </div>
                </div>
              ) : (
                <div key={i} className="flex flex-col gap-2">
                  <div className="card flex flex-col gap-3">
                    <p className={t.refused ? "text-warning" : "text-foreground"}>
                      {t.text}
                      {t.streaming && (
                        <span className="ml-0.5 inline-block h-4 w-[2px] animate-pulse bg-brand align-middle" />
                      )}
                    </p>
                    {t.citations && t.citations.length > 0 && (
                      <div className="flex flex-col gap-2 border-t border-line pt-3">
                        <span className="label">Sources</span>
                        {t.citations.map((c, j) => (
                          <div className="quote" key={j}>
                            <span className="font-semibold text-foreground">
                              {c.doc_id}
                              {c.section ? ` §${c.section}` : ""}
                            </span>{" "}
                            "{c.quote}"
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              ),
            )}
            <div ref={bottomRef} />
          </div>
        )}
      </div>

      {/* Composer */}
      <div className="flex-none">
        <div className="flex items-center gap-2 rounded-xl border border-line bg-surface p-2">
          <input
            className="field border-none bg-transparent focus:ring-0"
            placeholder="Ask about caps, receipts, approvals…"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && ask()}
            disabled={busy}
          />
          {busy ? (
            <button className="btn flex-none" onClick={stop}>
              Stop
            </button>
          ) : (
            <button className="btn btn-primary flex-none" onClick={() => ask()} disabled={!q.trim()}>
              Ask
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
