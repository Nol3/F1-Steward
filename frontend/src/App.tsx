import { useState } from "react";
import { DEMO_MODE } from "./demoData";
import { RegulationsPanel } from "./components/RegulationsPanel";
import { RaceEngineerPanel } from "./components/RaceEngineerPanel";
import { ForensicPanel } from "./components/ForensicPanel";
import { TriagePanel } from "./components/TriagePanel";

type TabId = "reglamento" | "race-engineer" | "forense" | "triage";

const TABS: { id: TabId; label: string; hint: string }[] = [
  { id: "reglamento", label: "Reglamento", hint: "RAG híbrido · citas verificables" },
  { id: "race-engineer", label: "Race Engineer", hint: "LangGraph · FastF1 · HITL" },
  { id: "forense", label: "Steward forense", hint: "Vídeo · expediente · firma" },
  { id: "triage", label: "Triage", hint: "Reglas · panel 3 · FTS5" },
];

const DOCS_URL =
  (import.meta.env.VITE_API_DOCS as string | undefined) ?? "http://127.0.0.1:8077/docs";

export default function App() {
  const [tab, setTab] = useState<TabId>("reglamento");

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      <div className="pointer-events-none fixed inset-x-0 top-0 h-64 bg-gradient-to-b from-sky-500/15 to-transparent" />
      <header className="relative border-b border-slate-800/80">
        <div className="mx-auto flex max-w-6xl flex-col gap-2 px-5 py-7 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <p className="text-xs font-semibold uppercase tracking-[0.28em] text-sky-400">
              F1 Steward · Workbench
            </p>
            <h1 className="mt-2 text-2xl font-semibold tracking-tight text-white sm:text-3xl">
              Cuatro módulos, un solo orquestador
            </h1>
            <p className="mt-2 max-w-2xl text-sm leading-relaxed text-slate-400">
              RAG sobre reglamentos FIA con citas comprobadas, ingeniero de carrera con
              telemetría y aprobación humana, steward forense que firma expedientes y triaje
              determinista con reglas, panel de tres comisarios y FTS5.
            </p>
          </div>
          <a
            className="text-sm font-medium text-sky-400 hover:text-sky-300"
            href={DOCS_URL}
            target="_blank"
            rel="noreferrer"
          >
            {DOCS_URL.includes("github.com") ? "Repo y API ↗" : "API /docs ↗"}
          </a>
        </div>
      </header>

      <main className="relative mx-auto max-w-6xl px-5 py-7">
        {DEMO_MODE && (
          <div className="mb-5 rounded-xl border border-amber-500/30 bg-amber-500/10 px-4 py-3 text-xs leading-relaxed text-amber-100">
            <strong className="font-semibold">Demo pública con datos precargados.</strong> Una
            consulta real de reglamento, una comparativa real de telemetría, un expediente
            sintético (sin metraje de TV) y tres packs de triaje determinista precargados. El
            backend FastAPI, el RAG y LangGraph están en el repositorio para ejecutarlos en local.
          </div>
        )}
        <div className="flex flex-wrap gap-2" role="tablist" aria-label="Módulos">
          {TABS.map((item) => {
            const active = item.id === tab;
            return (
              <button
                key={item.id}
                role="tab"
                aria-selected={active}
                onClick={() => setTab(item.id)}
                className={`rounded-xl border px-4 py-3 text-left transition ${
                  active
                    ? "border-sky-500/60 bg-sky-500/10 text-white shadow-lg shadow-sky-950/40"
                    : "border-slate-800 bg-slate-900/40 text-slate-300 hover:border-slate-700 hover:bg-slate-900/70"
                }`}
              >
                <span className="block text-sm font-semibold">{item.label}</span>
                <span className="mt-0.5 block text-xs text-slate-400">{item.hint}</span>
              </button>
            );
          })}
        </div>

        <div className="mt-6">
          {tab === "reglamento" && <RegulationsPanel />}
          {tab === "race-engineer" && <RaceEngineerPanel />}
          {tab === "forense" && <ForensicPanel />}
          {tab === "triage" && <TriagePanel />}
        </div>
      </main>

      <footer className="relative border-t border-slate-900 py-6 text-center text-xs text-slate-500">
        Apoyo al triaje: las decisiones finales las firma una persona. · Demo sin logos ni metraje de F1.
      </footer>
    </div>
  );
}
