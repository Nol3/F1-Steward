import { lazy, Suspense, useState } from "react";
import { DEMO_MODE } from "./demoFlag";

const RegulationsPanel = lazy(() =>
  import("./components/RegulationsPanel").then((m) => ({ default: m.RegulationsPanel })),
);
const RaceEngineerPanel = lazy(() =>
  import("./components/RaceEngineerPanel").then((m) => ({ default: m.RaceEngineerPanel })),
);
const ForensicPanel = lazy(() =>
  import("./components/ForensicPanel").then((m) => ({ default: m.ForensicPanel })),
);
const TriagePanel = lazy(() =>
  import("./components/TriagePanel").then((m) => ({ default: m.TriagePanel })),
);

type TabId = "reglamento" | "race-engineer" | "forense" | "triage";

const TABS: { id: TabId; label: string; hint: string }[] = [
  { id: "reglamento", label: "Reglamento", hint: "RAG híbrido · citas verificables" },
  { id: "race-engineer", label: "Race Engineer", hint: "LangGraph · FastF1 · HITL" },
  { id: "forense", label: "Steward forense", hint: "Vídeo · expediente · firma" },
  { id: "triage", label: "Triage", hint: "Reglas · panel 3 · FTS5" },
];

const DOCS_URL =
  (import.meta.env.VITE_API_DOCS as string | undefined) ?? "http://127.0.0.1:8077/docs";

const PORTFOLIO_URL = "https://nol3.vercel.app/";
const REPO_URL = "https://github.com/Nol3/F1-Steward";
const CASE_URL = "https://nol3.vercel.app/f1-steward/";

const LEGEND: { dot: string; label: string }[] = [
  { dot: "bg-blue-400", label: "dato determinista (pandas / Python)" },
  { dot: "bg-amber-400", label: "LLM" },
  { dot: "bg-emerald-400", label: "verificado" },
  { dot: "bg-rose-400", label: "bloqueado" },
];

export default function App() {
  const [tab, setTab] = useState<TabId>("reglamento");
  const docsIsRepo = DOCS_URL.includes("github.com");

  return (
    <div className="relative min-h-screen overflow-x-hidden bg-deep text-slate-100">
      {/* Fondo: misma rejilla de puntos y halos que el hero del portfolio */}
      <div className="pointer-events-none fixed inset-0 bg-grid" aria-hidden="true" />
      <div
        className="pointer-events-none fixed -left-24 top-24 h-[420px] w-[420px] rounded-full bg-blue-600/10 blur-[120px]"
        aria-hidden="true"
      />
      <div
        className="pointer-events-none fixed -right-24 bottom-10 h-[380px] w-[380px] rounded-full bg-cyan-500/10 blur-[110px]"
        aria-hidden="true"
      />

      <header className="relative border-b border-white/[0.06]">
        <div className="mx-auto flex max-w-6xl flex-col gap-5 px-5 py-7 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <a
              href={PORTFOLIO_URL}
              className="mono inline-flex items-center gap-1.5 text-xs text-slate-400 transition hover:text-white"
             
            >
              <span className="text-blue-400">&lt;</span>
              AC
              <span className="text-cyan-400">.</span>
              dev
              <span className="text-blue-400"> /&gt;</span>
              <span className="text-slate-400">/</span>
              <span>demos</span>
              <span className="text-slate-400">/</span>
              <span className="text-slate-200">f1-steward</span>
            </a>
            <p className="mono mt-5 text-xs font-medium uppercase tracking-[0.28em] text-blue-400">
              F1 Steward · Workbench
            </p>
            <h1 className="mt-2 text-2xl font-bold tracking-tight text-white sm:text-3xl">
              Cuatro módulos, un solo orquestador
            </h1>
            <p className="mt-2 max-w-2xl text-sm leading-relaxed text-slate-400">
              RAG sobre reglamentos FIA con citas comprobadas, ingeniero de carrera con
              telemetría y aprobación humana, steward forense que firma expedientes y triaje
              determinista con reglas, panel de tres comisarios y FTS5.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <a
              className="rounded-lg border border-white/10 bg-white/[0.04] px-3 py-1.5 font-medium text-slate-300 transition hover:border-white/20 hover:text-white"
              href={CASE_URL}
            >
              Ficha del proyecto ↗
            </a>
            <a
              className="rounded-lg border border-cyan-500/25 bg-cyan-500/10 px-3 py-1.5 font-medium text-cyan-300 transition hover:border-cyan-400/40 hover:text-cyan-200"
              href={REPO_URL}
            >
              GitHub ↗
            </a>
            <a
              className="rounded-lg bg-blue-600 px-3 py-1.5 font-medium text-white shadow-lg shadow-blue-500/25 transition hover:bg-blue-600"
              href={DOCS_URL}
              target="_blank"
              rel="noreferrer"
            >
              {docsIsRepo ? "Repo y API ↗" : "API /docs ↗"}
            </a>
          </div>
        </div>
      </header>

      <main className="relative mx-auto max-w-6xl px-5 py-7">
        {DEMO_MODE && (
          <div className="mb-5 rounded-xl border border-amber-500/25 bg-amber-500/[0.07] px-4 py-3 text-xs leading-relaxed text-amber-100/90">
            <strong className="font-semibold text-amber-200">Demo pública con datos precargados.</strong> Una
            consulta real de reglamento, una comparativa real de telemetría, un expediente
            sintético (sin metraje de TV) y cuatro packs de triaje determinista precargados
            (tres sintéticos y uno real de FastF1: Monza 2024, VER vs NOR). El
            backend FastAPI, el RAG y LangGraph están en el repositorio para ejecutarlos en local.
          </div>
        )}

        <div className="mono mb-4 flex flex-wrap items-center gap-x-4 gap-y-1.5 text-[11px] text-slate-400">
          <span className="uppercase tracking-[0.2em] text-slate-400">Código de color</span>
          {LEGEND.map((item) => (
            <span key={item.label} className="inline-flex items-center gap-1.5">
              <span className={`h-2 w-2 rounded-full ${item.dot}`} />
              {item.label}
            </span>
          ))}
        </div>

        <div className="flex flex-wrap gap-2" role="tablist" aria-label="Módulos">
          {TABS.map((item) => {
            const active = item.id === tab;
            return (
              <button
                key={item.id}
                role="tab"
                aria-selected={active}
                onClick={() => setTab(item.id)}
                className={`relative overflow-hidden rounded-2xl border px-4 py-3 text-left transition ${
                  active
                    ? "border-blue-500/40 bg-blue-600/[0.07] text-white shadow-lg shadow-blue-950/40"
                    : "border-white/[0.07] bg-card text-slate-300 hover:border-blue-500/25 hover:bg-card-hover"
                }`}
              >
                {active && (
                  <span
                    className="absolute inset-x-0 top-0 h-[2px] bg-gradient-to-r from-blue-500 via-cyan-400 to-blue-500"
                    aria-hidden="true"
                  />
                )}
                <span className="block text-sm font-semibold">{item.label}</span>
                <span className="mt-0.5 block text-xs text-slate-400">{item.hint}</span>
              </button>
            );
          })}
        </div>

        <div className="mt-6">
          <Suspense
            fallback={
              <div className="card p-5 text-sm text-slate-400" role="status">
                Cargando módulo…
              </div>
            }
          >
            {tab === "reglamento" && <RegulationsPanel />}
            {tab === "race-engineer" && <RaceEngineerPanel />}
            {tab === "forense" && <ForensicPanel />}
            {tab === "triage" && <TriagePanel />}
          </Suspense>
        </div>
      </main>

      <footer className="relative border-t border-white/[0.06] py-6 text-center text-xs text-slate-400">
        <p className="mono px-5">
          Apoyo al triaje: las decisiones finales las firma una persona. · Demo sin logos ni metraje de F1.
        </p>
        <p className="mt-2">
          Proyecto de{" "}
          <a className="text-blue-400 hover:text-blue-300" href={PORTFOLIO_URL}>
            Alejandro Cárdenas
          </a>
          {" · "}
          <a className="text-blue-400 hover:text-blue-300" href={REPO_URL}>
            github.com/Nol3/F1-Steward
          </a>
          {" · MIT"}
        </p>
      </footer>
    </div>
  );
}
