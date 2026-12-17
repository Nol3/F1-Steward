import { useEffect, useState, type FormEvent } from "react";
import triageDemo from "../demo/triage.json";
import { ApiError, runTriage, type TriageResult } from "../api";
import { DEMO_DELAY_MS, DEMO_MODE } from "../demoFlag";

interface TriageExample {
  id: string;
  label: string;
  pack: Record<string, unknown>;
  result: TriageResult;
}

const EXAMPLES = (triageDemo.examples ?? []) as unknown as TriageExample[];

function errorText(err: unknown): string {
  if (err instanceof ApiError) return err.message;
  if (err instanceof Error) return err.message;
  return "Error inesperado";
}

function fmt(value: unknown, digits = 2): string {
  if (typeof value === "number") return Number.isFinite(value) ? value.toFixed(digits) : "—";
  if (typeof value === "boolean") return value ? "sí" : "no";
  if (value === null || value === undefined) return "—";
  return String(value);
}

const VERDICT_STYLE: Record<string, string> = {
  PENALTY: "border-rose-500/50 bg-rose-500/15 text-rose-200",
  NFA: "border-emerald-500/50 bg-emerald-500/15 text-emerald-200",
  REVIEW: "border-amber-500/50 bg-amber-500/15 text-amber-200",
};

const SEVERITY_STYLE: Record<string, string> = {
  high: "bg-rose-500/15 text-rose-300",
  medium: "bg-amber-500/15 text-amber-300",
  low: "bg-sky-700/15 text-sky-300",
};

export function TriagePanel() {
  const [selectedId, setSelectedId] = useState(EXAMPLES[0]?.id ?? "");
  const [result, setResult] = useState<TriageResult | null>(DEMO_MODE ? (EXAMPLES[0]?.result ?? null) : null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!DEMO_MODE) return;
    const example = EXAMPLES.find((item) => item.id === selectedId);
    if (example) setResult(example.result);
  }, [selectedId]);

  const selected = EXAMPLES.find((item) => item.id === selectedId);

  function downloadJson() {
    if (!result) return;
    const blob = new Blob([JSON.stringify(result, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `triage-${selectedId || "resultado"}.json`;
    anchor.click();
    URL.revokeObjectURL(url);
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selected || loading) return;
    setLoading(true);
    setError(null);
    try {
      const next = await runTriage(selected.pack);
      setResult(next);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setLoading(false);
    }
  }

  const verdict = result?.verdict ?? "REVIEW";

  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,0.95fr)_minmax(0,1.05fr)]">
      <section className="card p-5 sm:p-6">
        <p className="text-xs font-semibold uppercase tracking-[0.22em] text-sky-400">
          Triage · determinista
        </p>
        <h2 className="mt-2 text-xl font-semibold text-white">Tres comisarios, reglas y datos</h2>
        <p className="mt-2 text-sm leading-relaxed text-slate-400">
          Cinemática alrededor del contacto, predicados con procedencia, reglas simbólicas
          (Apéndice L / Reglamento Deportivo), panel de tres dictámenes y consenso 2 de 3. Sin
          LLM, sin claves y sin coste: el mismo pack da siempre el mismo resultado. El título no
          se usa como pista (se puede activar como ablación).
        </p>

        <form className="mt-5 space-y-4" onSubmit={handleSubmit}>
          <label className="block text-sm text-slate-300">
            Pack de incidente
            <select
              className="mt-1.5 w-full rounded-xl border border-slate-700 bg-slate-950/70 px-3 py-2.5 text-sm text-slate-100"
              value={selectedId}
              onChange={(event) => {
                setSelectedId(event.target.value);
                if (!DEMO_MODE) setResult(null);
              }}
            >
              {EXAMPLES.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.label}
                </option>
              ))}
            </select>
          </label>
          {selected && (
            <p className="rounded-xl border border-slate-800 bg-slate-900/50 px-3 py-2 text-xs leading-relaxed text-slate-400">
              {selected.label}
            </p>
          )}
          <button
            type="submit"
            disabled={loading || !selected}
            className="rounded-xl bg-sky-700 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-sky-700 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {loading ? "Analizando…" : "Analizar incidente"}
          </button>
        </form>

        {error && (
          <p className="mt-4 rounded-xl border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-sm text-rose-200">
            {error}
          </p>
        )}

        {result && (
          <div className="mt-5 space-y-3 border-t border-slate-800 pt-4">
            <p className="text-xs font-semibold uppercase tracking-[0.2em] text-slate-400">
              Seeds FTS5 generadas
            </p>
            <ul className="space-y-1 text-xs text-slate-400">
              {(result.query_seeds ?? []).map((seed) => (
                <li key={seed}>· {seed}</li>
              ))}
            </ul>
            <p className="text-[11px] leading-relaxed text-slate-400">
              {DEMO_MODE ? "Demo estática: resultado precargado con el mismo código del endpoint. " : ""}
              Human-in-the-loop obligatorio: la decisión final la firma una persona.
            </p>
          </div>
        )}
      </section>

      <section className="card p-5 sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-white">Dictamen explicable</h2>
            {result && (
              <p className="mt-1 text-xs text-slate-400">
                {result.incident_id} · hash {result.pack_hash} · {result.rules_version}
              </p>
            )}
          </div>
          {result && (
            <div className="flex flex-wrap items-center gap-2">
              <span className={`rounded-xl border px-3 py-1.5 text-sm font-bold ${VERDICT_STYLE[verdict] ?? VERDICT_STYLE.REVIEW}`}>
                {verdict}
              </span>
              <button
                type="button"
                onClick={downloadJson}
                className="rounded-xl border border-slate-700 px-3 py-1.5 text-xs font-semibold text-slate-200 transition hover:border-sky-400 hover:text-white"
                aria-label="Descargar el resultado del triaje en JSON"
              >
                Descargar JSON
              </button>
            </div>
          )}
        </div>

        {loading && DEMO_DELAY_MS > 0 && <p className="mt-3 text-sm text-slate-400">Ejecutando reglas y panel…</p>}
        {!result && !loading && (
          <p className="mt-3 text-sm text-slate-400">
            Elige un pack y pulsa «Analizar incidente» para ver cinemática, reglas, votos y citas.
          </p>
        )}

        {result && (
          <div className="mt-4 space-y-5">
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
              <Metric label="Veredicto simbólico" value={fmt(result.symbolic_verdict)} />
              <Metric label="Consenso" value={fmt(result.panel.consensus)} />
              <Metric label="Título usado" value={result.title_used ? "sí (ablación)" : "no"} />
              <Metric label="Gap mínimo" value={`${fmt(result.kinematics.gap_m)} m`} />
              <Metric label="Overlap" value={fmt(result.kinematics.overlap_proxy)} />
              <Metric label="Frenada mutua" value={fmt(result.kinematics.both_braking)} />
              <Metric label="Cierre duro" value={fmt(result.kinematics.closing_hard)} />
              <Metric label="Δv A" value={`${fmt(result.kinematics.delta_v_a_kmh, 1)} km/h`} />
              <Metric label="Contacto" value={fmt(result.kinematics.collision_likely)} />
            </div>

            <div>
              <h3 className="text-xs font-semibold uppercase tracking-[0.2em] text-slate-400">
                Reglas disparadas
              </h3>
              <ul className="mt-2 space-y-2">
                {(result.rules.fired_rules ?? []).map((rule) => (
                  <li key={rule.rule_id} className="rounded-xl border border-slate-800 bg-slate-950/40 p-3">
                    <div className="flex flex-wrap items-center gap-2">
                      <code className="text-xs font-semibold text-sky-300">{rule.rule_id}</code>
                      <span className={`rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase ${SEVERITY_STYLE[rule.severity] ?? ""}`}>
                        {rule.severity}
                      </span>
                      <span className="text-[11px] text-slate-400">{(rule.references ?? []).join(" · ")}</span>
                    </div>
                    <p className="mt-1 text-xs leading-relaxed text-slate-300">{rule.rationale}</p>
                  </li>
                ))}
              </ul>
            </div>

            <div>
              <h3 className="text-xs font-semibold uppercase tracking-[0.2em] text-slate-400">
                Panel de comisarios
              </h3>
              <div className="mt-2 grid gap-2 sm:grid-cols-3">
                {(result.panel.votes ?? []).map((vote) => (
                  <div key={vote.agent} className="rounded-xl border border-slate-800 bg-slate-950/40 p-3">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-white">{vote.agent}</span>
                      <span className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${VERDICT_STYLE[vote.position] ?? ""}`}>
                        {vote.position}
                      </span>
                    </div>
                    <p className="mt-1.5 text-[11px] leading-relaxed text-slate-400">{vote.rationale}</p>
                  </div>
                ))}
              </div>
            </div>

            <div>
              <h3 className="text-xs font-semibold uppercase tracking-[0.2em] text-slate-400">
                Citas del reglamento (BM25 · FTS5)
              </h3>
              {result.citations && result.citations.length > 0 ? (
                <ul className="mt-2 space-y-2">
                  {result.citations.map((cite) => (
                    <li key={`${cite.chunk_id ?? cite.citation}-${cite.page}`} className="rounded-xl border border-emerald-500/25 bg-emerald-500/5 p-3">
                      <p className="text-xs font-semibold text-emerald-200">{cite.citation}</p>
                      <p className="mt-1 text-[11px] leading-relaxed text-slate-400">{cite.text}</p>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="mt-2 rounded-xl border border-slate-800 bg-slate-950/40 p-3 text-xs leading-relaxed text-slate-400">
                  {result.citations_note ||
                    "Sin citas FTS5 para este pack. El veredicto se apoya solo en cinemática y reglas; no se inventa una fuente."}
                </p>
              )}
            </div>

            <p className="text-[11px] leading-relaxed text-slate-400">
              Contrato: {String((result.kinematics as Record<string, unknown>).schema_version ?? "triage-kinematics-2026.1")} ·
              unidades t s, x/y m, speed km/h (los campos desconocidos se muestran como «—», nunca como «no»).
            </p>
            <p className="text-[11px] leading-relaxed text-slate-400">{result.disclaimer}</p>
          </div>
        )}
      </section>
    </div>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl border border-slate-800 bg-slate-950/50 px-3 py-2">
      <p className="text-[10px] uppercase tracking-wide text-slate-400">{label}</p>
      <p className="mt-0.5 text-sm font-semibold text-slate-100">{value}</p>
    </div>
  );
}
