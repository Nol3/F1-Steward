import { useEffect, useState, type FormEvent } from "react";
import {
  ApiError,
  approveChat,
  fetchBlob,
  sendChat,
  type ChatResponse,
  type PendingApproval,
} from "../api";

function errorText(err: unknown): string {
  if (err instanceof ApiError) return err.message;
  if (err instanceof Error) return err.message;
  return "Error inesperado";
}

function showValue(value: unknown): string {
  if (value === null || value === undefined) return "—";
  if (typeof value === "string" || typeof value === "number" || typeof value === "boolean") {
    return String(value);
  }
  return JSON.stringify(value);
}

function PlotImage({ path }: { path: string }) {
  const [url, setUrl] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let active = true;
    let objectUrl: string | null = null;
    const filename = path.split(/[\\/]/).pop() ?? path;
    fetchBlob(`/plots/${encodeURIComponent(filename)}`)
      .then((blob) => {
        if (!active) return;
        objectUrl = URL.createObjectURL(blob);
        setUrl(objectUrl);
      })
      .catch(() => {
        if (active) setFailed(true);
      });
    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [path]);

  if (failed) {
    return (
      <p className="rounded-lg border border-slate-800 bg-slate-950/60 px-3 py-2 text-xs text-slate-500">
        No se pudo cargar la gráfica: <span className="mono">{path}</span>
      </p>
    );
  }
  if (!url) {
    return <p className="text-xs text-slate-500">Cargando gráfica…</p>;
  }
  return (
    <figure className="overflow-hidden rounded-xl border border-slate-800 bg-slate-950/60">
      <img src={url} alt={`Gráfica de telemetría ${path}`} className="w-full" />
      <figcaption className="mono truncate px-3 py-2 text-[11px] text-slate-500">{path}</figcaption>
    </figure>
  );
}

interface UiMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  response?: ChatResponse;
}

function newId(): string {
  return typeof crypto !== "undefined" && "randomUUID" in crypto
    ? crypto.randomUUID()
    : `${Date.now()}-${Math.random()}`;
}

export function RaceEngineerPanel() {
  const [threadId, setThreadId] = useState(() => `ui-${newId().slice(0, 8)}`);
  const [messages, setMessages] = useState<UiMessage[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState<PendingApproval | null>(null);
  const [comment, setComment] = useState("");

  async function handleSend(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const text = input.trim();
    if (!text || loading || pending) return;
    setInput("");
    setError(null);
    setMessages((prev) => [...prev, { id: newId(), role: "user", content: text }]);
    setLoading(true);
    try {
      const response = await sendChat({ message: text, thread_id: threadId, user_id: "workbench" });
      setMessages((prev) => [
        ...prev,
        { id: newId(), role: "assistant", content: response.answer, response },
      ]);
      setPending(response.pending_approval);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setLoading(false);
    }
  }

  async function handleDecision(decision: "approve" | "reject" | "edit") {
    if (!pending || loading) return;
    setLoading(true);
    setError(null);
    try {
      const response = await approveChat({
        thread_id: threadId,
        decision,
        comment: comment.trim() || undefined,
      });
      setPending(response.pending_approval);
      setComment("");
      setMessages((prev) => [
        ...prev,
        { id: newId(), role: "assistant", content: response.answer, response },
      ]);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setLoading(false);
    }
  }

  function resetConversation() {
    setThreadId(`ui-${newId().slice(0, 8)}`);
    setMessages([]);
    setPending(null);
    setError(null);
    setComment("");
  }

  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(264px,0.72fr)_minmax(0,1.28fr)]">
      <aside className="card h-fit p-5 sm:p-6">
        <p className="text-xs font-semibold uppercase tracking-[0.22em] text-sky-400">
          P2 · Race Engineer
        </p>
        <h2 className="mt-2 text-xl font-semibold text-white">Agente de telemetría</h2>
        <p className="mt-2 text-sm leading-relaxed text-slate-400">
          Grafo LangGraph con router, 4 herramientas FastF1, memoria SQLite por hilo y aprobación
          humana antes de una orden de parada.
        </p>
        <dl className="mt-5 space-y-3 text-xs">
          <div className="rounded-xl border border-slate-800 bg-slate-950/50 px-3 py-2.5">
            <dt className="text-slate-500">thread_id</dt>
            <dd className="mono mt-1 break-all text-sky-300">{threadId}</dd>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/50 px-3 py-2.5">
            <dt className="text-slate-500">Memoria</dt>
            <dd className="mt-1 text-slate-300">SQLite · contexto multi-turno</dd>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/50 px-3 py-2.5">
            <dt className="text-slate-500">Regla de datos</dt>
            <dd className="mt-1 text-slate-300">La telemetría cruda nunca entra al LLM</dd>
          </div>
        </dl>
        <button
          type="button"
          onClick={resetConversation}
          className="mt-5 w-full rounded-xl border border-slate-700 px-3 py-2 text-sm font-medium text-slate-200 transition hover:border-slate-500 hover:bg-slate-800/60"
        >
          Nueva conversación
        </button>
        <div className="mt-4 space-y-1.5 text-xs text-slate-500">
          <p>Prueba: «Compara la vuelta rápida de VER y NOR en Monza 2024».</p>
          <p>Prueba: «¿Cuándo debo parar en boxes en la vuelta 30?»</p>
        </div>
      </aside>

      <section className="card flex min-h-[540px] flex-col p-5 sm:p-6">
        <div className="flex items-center justify-between gap-3">
          <h2 className="text-lg font-semibold text-white">Conversación</h2>
          <span className="rounded-full border border-slate-700 px-2.5 py-1 text-xs text-slate-400">
            HITL activo
          </span>
        </div>

        <div className="mt-4 flex-1 space-y-4 overflow-y-auto pr-1">
          {messages.length === 0 && (
            <div className="rounded-2xl border border-dashed border-slate-800 p-8 text-center text-sm text-slate-500">
              Pregunta por telemetría, reglamento o estrategia. Si el cálculo pide aprobación, el
              grafo se pausa y aparece la tarjeta de decisión humana.
            </div>
          )}

          {messages.map((message) => (
            <div
              key={message.id}
              className={message.role === "user" ? "flex justify-end" : "flex justify-start"}
            >
              <div
                className={`max-w-[92%] rounded-2xl px-4 py-3 text-sm leading-relaxed ${
                  message.role === "user"
                    ? "bg-sky-500 text-slate-950"
                    : "border border-slate-800 bg-slate-950/60 text-slate-100"
                }`}
              >
                <p className="whitespace-pre-wrap">{message.content}</p>

                {message.response && (
                  <div className="mt-3 space-y-2 border-t border-slate-800 pt-3">
                    <div className="flex flex-wrap gap-1.5 text-xs">
                      <span className="rounded-full bg-amber-500/15 px-2 py-0.5 text-amber-200">
                        intención: {message.response.intent || "—"}
                      </span>
                      {message.response.trace_id && (
                        <span className="mono rounded-full bg-slate-800 px-2 py-0.5 text-slate-400">
                          traza {message.response.trace_id}
                        </span>
                      )}
                    </div>
                    {message.response.citations.length > 0 && (
                      <div className="space-y-1.5">
                        {message.response.citations.map((citation) => (
                          <div
                            key={citation.article}
                            className={`rounded-lg border px-2.5 py-1.5 text-xs ${
                              citation.status === "valid"
                                ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-100"
                                : "border-rose-500/40 bg-rose-500/10 text-rose-100"
                            }`}
                          >
                            <div className="flex flex-wrap items-center gap-2">
                              <span className="font-semibold">
                                {citation.status === "valid" ? "✓" : "✗"} Art. {citation.article}
                              </span>
                              {citation.source && (
                                <span className="text-emerald-200/80">{citation.source}</span>
                              )}
                              {citation.page != null && <span>p. {citation.page}</span>}
                              {!citation.verified && (
                                <span>{citation.reason ?? "no verificada en las fuentes"}</span>
                              )}
                              {citation.verified && citation.support != null && (
                                <span className="ml-auto text-emerald-200/70">
                                  respaldo léxico {Math.round(citation.support * 100)} %
                                </span>
                              )}
                            </div>
                            {citation.evidence && (
                              <p className="mt-1 text-[11px] leading-relaxed text-emerald-100/70">
                                «{citation.evidence}»
                              </p>
                            )}
                          </div>
                        ))}
                      </div>
                    )}
                    {message.response.plot_paths.map((path) => (
                      <PlotImage key={path} path={path} />
                    ))}
                  </div>
                )}
              </div>
            </div>
          ))}

          {loading && <p className="text-sm text-slate-400">El agente está trabajando…</p>}

          {pending && (
            <div className="rounded-2xl border border-amber-500/40 bg-amber-500/10 p-4">
              <p className="text-xs font-semibold uppercase tracking-wider text-amber-300">
                Aprobación humana requerida
              </p>
              <p className="mt-2 text-sm font-medium text-amber-50">
                {pending.question ?? "El grafo se ha pausado esperando tu decisión."}
              </p>
              <dl className="mt-3 grid grid-cols-2 gap-2 text-xs text-amber-100/80">
                <div>
                  <dt>Recomendación</dt>
                  <dd className="mono mt-0.5 text-amber-50">{showValue(pending.recommendation)}</dd>
                </div>
                <div>
                  <dt>Confianza</dt>
                  <dd className="mono mt-0.5 text-amber-50">{showValue(pending.confidence)}</dd>
                </div>
                {pending.reasoning && (
                  <div className="col-span-2">
                    <dt>Motivo</dt>
                    <dd className="mt-0.5 text-amber-50">{pending.reasoning}</dd>
                  </div>
                )}
              </dl>
              <label className="mt-3 block text-xs text-amber-100/80">
                Comentario (opcional)
                <input
                  className="mt-1 w-full rounded-lg border border-amber-500/30 bg-slate-950/60 px-3 py-2 text-sm text-slate-100 outline-none focus:border-amber-400"
                  value={comment}
                  onChange={(event) => setComment(event.target.value)}
                  placeholder="Ej.: esperar una vuelta más"
                />
              </label>
              <div className="mt-3 flex flex-wrap gap-2">
                <button
                  type="button"
                  disabled={loading}
                  onClick={() => handleDecision("approve")}
                  className="rounded-lg bg-emerald-500 px-3 py-2 text-sm font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-50"
                >
                  Aprobar
                </button>
                <button
                  type="button"
                  disabled={loading}
                  onClick={() => handleDecision("reject")}
                  className="rounded-lg bg-rose-500 px-3 py-2 text-sm font-semibold text-slate-950 hover:bg-rose-400 disabled:opacity-50"
                >
                  Rechazar
                </button>
                <button
                  type="button"
                  disabled={loading}
                  onClick={() => handleDecision("edit")}
                  className="rounded-lg border border-amber-400/50 px-3 py-2 text-sm font-medium text-amber-100 hover:bg-amber-500/10 disabled:opacity-50"
                >
                  Editar decisión
                </button>
              </div>
            </div>
          )}

          {error && (
            <p className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-sm text-rose-200">
              {error}
            </p>
          )}
        </div>

        <form className="mt-4 flex gap-2 border-t border-slate-800 pt-4" onSubmit={handleSend}>
          <input
            className="min-w-0 flex-1 rounded-xl border border-slate-700 bg-slate-950/70 px-3 py-2.5 text-sm text-slate-100 outline-none focus:border-sky-500 disabled:opacity-60"
            value={input}
            onChange={(event) => setInput(event.target.value)}
            disabled={loading || pending !== null}
            placeholder={pending ? "Resuelve la aprobación para continuar" : "Pregunta al ingeniero de carrera…"}
          />
          <button
            type="submit"
            disabled={loading || pending !== null || !input.trim()}
            className="rounded-xl bg-sky-500 px-4 py-2.5 text-sm font-semibold text-slate-950 hover:bg-sky-400 disabled:cursor-not-allowed disabled:opacity-50"
          >
            Enviar
          </button>
        </form>
      </section>
    </div>
  );
}
