import { useState, type FormEvent } from "react";
import { askRegulations, ApiError, type RegulationAnswer, type RegulationRequest } from "../api";

function errorText(err: unknown): string {
  if (err instanceof ApiError) return err.message;
  if (err instanceof Error) return err.message;
  return "Error inesperado";
}

export function RegulationsPanel() {
  const [question, setQuestion] = useState(
    "¿Qué sanción se aplica por exceso de velocidad en el pit lane?",
  );
  const [k, setK] = useState(5);
  const [year, setYear] = useState("");
  const [section, setSection] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [answer, setAnswer] = useState<RegulationAnswer | null>(null);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const clean = question.trim();
    if (!clean || loading) return;
    setLoading(true);
    setError(null);
    const payload: RegulationRequest = { question: clean, k };
    if (year.trim()) payload.year = Number(year);
    if (section.trim()) payload.section = section.trim().toUpperCase();
    try {
      setAnswer(await askRegulations(payload));
    } catch (err) {
      setError(errorText(err));
      setAnswer(null);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,1.05fr)_minmax(0,0.95fr)]">
      <section className="card p-5 sm:p-6">
        <p className="text-xs font-semibold uppercase tracking-[0.22em] text-sky-400">
          P1 · Virtual Steward
        </p>
        <h2 className="mt-2 text-xl font-semibold text-white">Pregunta al reglamento</h2>
        <p className="mt-2 text-sm leading-relaxed text-slate-400">
          Recuperación híbrida (Qdrant + BM25 + reranking) y respuesta con cita literal. Si el
          modelo cita un artículo que no está en las fuentes, se marca en rojo.
        </p>

        <form className="mt-5 space-y-4" onSubmit={handleSubmit}>
          <label className="block text-sm text-slate-300">
            Pregunta
            <textarea
              className="mt-1.5 w-full rounded-xl border border-slate-700 bg-slate-950/70 px-3 py-2.5 text-sm text-slate-100 outline-none transition focus:border-sky-500"
              rows={4}
              value={question}
              onChange={(event) => setQuestion(event.target.value)}
              placeholder="Ej.: ¿Qué artículo regula el safety car?"
            />
          </label>
          <div className="grid grid-cols-3 gap-3">
            <label className="block text-xs text-slate-400">
              k (fuentes)
              <select
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950/70 px-2 py-2 text-sm text-slate-100"
                value={k}
                onChange={(event) => setK(Number(event.target.value))}
              >
                {[3, 4, 5, 6, 8].map((value) => (
                  <option key={value} value={value}>
                    {value}
                  </option>
                ))}
              </select>
            </label>
            <label className="block text-xs text-slate-400">
              Año (opcional)
              <input
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950/70 px-2 py-2 text-sm text-slate-100"
                inputMode="numeric"
                placeholder="2024"
                value={year}
                onChange={(event) => setYear(event.target.value)}
              />
            </label>
            <label className="block text-xs text-slate-400">
              Sección (opcional)
              <input
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950/70 px-2 py-2 text-sm text-slate-100"
                maxLength={2}
                placeholder="B"
                value={section}
                onChange={(event) => setSection(event.target.value)}
              />
            </label>
          </div>
          <button
            type="submit"
            disabled={loading || !question.trim()}
            className="rounded-xl bg-sky-500 px-4 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-sky-400 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {loading ? "Consultando el reglamento…" : "Preguntar al reglamento"}
          </button>
        </form>

        {error && (
          <p className="mt-4 rounded-xl border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-sm text-rose-200">
            {error}
          </p>
        )}
      </section>

      <section className="card p-5 sm:p-6">
        <div className="flex items-center justify-between gap-3">
          <h2 className="text-lg font-semibold text-white">Respuesta</h2>
          {answer && (
            <span
              className={`rounded-full px-2.5 py-1 text-xs font-medium ${
                answer.citations_ok
                  ? "bg-emerald-500/15 text-emerald-300"
                  : "bg-rose-500/15 text-rose-300"
              }`}
            >
              {answer.citations_ok ? "Citas verificadas" : "Citas inválidas detectadas"}
            </span>
          )}
        </div>

        {!answer && !loading && (
          <p className="mt-3 text-sm text-slate-500">
            La respuesta aparece aquí con sus fuentes y la comprobación de citas.
          </p>
        )}
        {loading && <p className="mt-3 text-sm text-slate-400">Cargando índice y generando…</p>}

        {answer && (
          <div className="mt-4 space-y-4">
            <p className="whitespace-pre-wrap text-sm leading-relaxed text-slate-100">
              {answer.answer}
            </p>

            <div className="flex flex-wrap gap-1.5">
              {answer.citations_valid.map((cite) => (
                <span
                  key={`ok-${cite}`}
                  className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-2 py-1 text-xs text-emerald-200"
                >
                  ✓ Art. {cite}
                </span>
              ))}
              {answer.citations_invalid.map((cite) => (
                <span
                  key={`bad-${cite}`}
                  className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-2 py-1 text-xs text-rose-200"
                >
                  ✗ {cite} (no está en las fuentes)
                </span>
              ))}
            </div>

            <dl className="grid grid-cols-2 gap-2 text-xs text-slate-400 sm:grid-cols-4">
              <div>
                <dt>Modelo</dt>
                <dd className="mono mt-0.5 text-slate-200">{answer.model ?? "—"}</dd>
              </div>
              <div>
                <dt>Latencia</dt>
                <dd className="mono mt-0.5 text-slate-200">
                  {answer.latency_ms != null ? `${Math.round(answer.latency_ms)} ms` : "—"}
                </dd>
              </div>
              <div>
                <dt>Coste</dt>
                <dd className="mono mt-0.5 text-slate-200">
                  {answer.cost_usd != null ? `$${answer.cost_usd.toFixed(6)}` : "—"}
                </dd>
              </div>
              <div>
                <dt>Traza</dt>
                <dd className="mono mt-0.5 truncate text-slate-200">{answer.trace_id ?? "—"}</dd>
              </div>
            </dl>

            <div>
              <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                Fuentes recuperadas ({answer.sources.length})
              </h3>
              <div className="mt-2 space-y-2">
                {answer.sources.map((source, index) => (
                  <details
                    key={`${source.doc_id}-${index}`}
                    className="rounded-xl border border-slate-800 bg-slate-950/50 px-3 py-2"
                  >
                    <summary className="cursor-pointer text-xs font-medium text-slate-200">
                      [{index + 1}] {source.citation}
                      <span className="ml-2 text-slate-500">score {source.score.toFixed(3)}</span>
                    </summary>
                    {source.title && (
                      <p className="mt-2 text-xs font-medium text-slate-300">{source.title}</p>
                    )}
                    <p className="mt-2 whitespace-pre-wrap text-xs leading-relaxed text-slate-400">
                      {source.text}
                    </p>
                  </details>
                ))}
              </div>
            </div>
          </div>
        )}
      </section>
    </div>
  );
}
