import { useEffect, useState, type FormEvent } from "react";
import {
  ApiError,
  getCase,
  getCasePdf,
  getCaseStrip,
  listCases,
  saveBlob,
  signCase,
  type CaseDetail,
  type CaseSummary,
  type SignDecision,
} from "../api";

function errorText(err: unknown): string {
  if (err instanceof ApiError) return err.message;
  if (err instanceof Error) return err.message;
  return "Error inesperado";
}

function textField(value: unknown, fallback = "—"): string {
  return typeof value === "string" && value.trim() ? value : fallback;
}

export function ForensicPanel() {
  const [cases, setCases] = useState<CaseSummary[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<CaseDetail | null>(null);
  const [loadingCases, setLoadingCases] = useState(true);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const [decision, setDecision] = useState<SignDecision>("approve");
  const [firmadoPor, setFirmadoPor] = useState("");
  const [comentario, setComentario] = useState("");
  const [sancionCorregida, setSancionCorregida] = useState("");
  const [signing, setSigning] = useState(false);
  const [pdfBusy, setPdfBusy] = useState(false);

  const [stripUrl, setStripUrl] = useState<string | null>(null);
  const [stripFailed, setStripFailed] = useState(false);

  async function refreshCases(keep?: string) {
    const data = await listCases();
    setCases(data);
    setSelectedId((current) => {
      const wanted = keep ?? current;
      if (wanted && data.some((item) => item.id === wanted)) return wanted;
      return data[0]?.id ?? null;
    });
  }

  useEffect(() => {
    let active = true;
    setLoadingCases(true);
    refreshCases()
      .catch((err) => {
        if (active) setError(errorText(err));
      })
      .finally(() => {
        if (active) setLoadingCases(false);
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!selectedId) {
      setDetail(null);
      return;
    }
    let active = true;
    setLoadingDetail(true);
    setError(null);
    setSuccess(null);
    getCase(selectedId)
      .then((data) => {
        if (active) setDetail(data);
      })
      .catch((err) => {
        if (active) setError(errorText(err));
      })
      .finally(() => {
        if (active) setLoadingDetail(false);
      });
    return () => {
      active = false;
    };
  }, [selectedId]);

  const selected = cases.find((item) => item.id === selectedId) ?? null;

  useEffect(() => {
    let active = true;
    let objectUrl: string | null = null;
    setStripUrl(null);
    setStripFailed(false);
    if (!selectedId || !selected?.has_strip) return;
    getCaseStrip(selectedId)
      .then((blob) => {
        if (!active) return;
        objectUrl = URL.createObjectURL(blob);
        setStripUrl(objectUrl);
      })
      .catch(() => {
        if (active) setStripFailed(true);
      });
    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [selectedId, selected?.has_strip, detail?.expediente]);

  async function handleDownloadPdf() {
    if (!selectedId || pdfBusy) return;
    setPdfBusy(true);
    setError(null);
    try {
      saveBlob(await getCasePdf(selectedId), `expediente_${selectedId}.pdf`);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setPdfBusy(false);
    }
  }

  async function handleSign(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedId || signing) return;
    if (!firmadoPor.trim()) {
      setError("Indica tu nombre para firmar el expediente.");
      return;
    }
    if (decision === "edit" && !sancionCorregida.trim()) {
      setError("Para corregir la sanción, escribe la sanción corregida.");
      return;
    }
    setSigning(true);
    setError(null);
    setSuccess(null);
    try {
      const result = await signCase(selectedId, {
        decision,
        firmado_por: firmadoPor.trim(),
        comentario: comentario.trim() || undefined,
        sancion_corregida: decision === "edit" ? sancionCorregida.trim() : undefined,
      });
      setDetail(result);
      setComentario("");
      setSancionCorregida("");
      setSuccess(`Expediente firmado: ${decision} por ${firmadoPor.trim()}.`);
      await refreshCases(selectedId);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setSigning(false);
    }
  }

  const expediente = detail?.expediente;
  const observacion =
    expediente && typeof expediente.observacion === "object" && expediente.observacion !== null
      ? (expediente.observacion as Record<string, unknown>)
      : null;
  const resumen = typeof observacion?.resumen === "string" ? observacion.resumen : null;
  const categoria =
    expediente && typeof expediente.categoria === "string" ? expediente.categoria : null;
  const sancion = textField(expediente?.sancion_propuesta, "—");
  const decisionHumana =
    expediente && typeof expediente.decision_humana === "string" ? expediente.decision_humana : null;
  const aprobadoPor =
    expediente && typeof expediente.aprobado_por === "string" ? expediente.aprobado_por : null;
  const firmadoEn =
    expediente && typeof expediente.firmado_en === "string" ? expediente.firmado_en : null;
  const queCambio =
    expediente && Array.isArray(expediente.que_cambio)
      ? expediente.que_cambio.map((item) => String(item))
      : [];
  const generado =
    expediente && typeof expediente.generado === "string" ? expediente.generado : null;
  const video =
    expediente && typeof expediente.video === "string"
      ? expediente.video.split(/[\\/]/).pop() ?? expediente.video
      : selected?.video ?? "—";

  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(250px,0.72fr)_minmax(0,1.28fr)]">
      <aside className="card h-fit p-5 sm:p-6">
        <p className="text-xs font-semibold uppercase tracking-[0.22em] text-sky-400">
          P3 · Steward forense
        </p>
        <h2 className="mt-2 text-xl font-semibold text-white">Expedientes</h2>
        <p className="mt-2 text-sm leading-relaxed text-slate-400">
          Clip → fotogramas → observación con doble opinión → categoría y precedentes → expediente
          firmable. La sanción se muestra como reparto, no como predicción.
        </p>

        <div className="mt-5 flex items-center justify-between">
          <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">
            Casos ({cases.length})
          </span>
          <button
            type="button"
            onClick={() => {
              refreshCases().catch((err) => setError(errorText(err)));
            }}
            className="text-xs text-sky-400 hover:text-sky-300"
          >
            Recargar
          </button>
        </div>

        <div className="mt-2 space-y-2">
          {loadingCases && <p className="text-sm text-slate-500">Cargando casos…</p>}
          {!loadingCases && cases.length === 0 && (
            <p className="rounded-xl border border-dashed border-slate-800 p-4 text-xs leading-relaxed text-slate-500">
              No hay expedientes generados en <span className="mono">data/outputs/expedientes/</span>.
              En una copia pública es lo esperado: no se redistribuyen clips ni expedientes con
              metraje de TV. Genera uno con <span className="mono">scripts/analizar_incidente.py</span>.
            </p>
          )}
          {cases.map((item) => {
            const active = item.id === selectedId;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => setSelectedId(item.id)}
                className={`w-full rounded-xl border px-3 py-3 text-left transition ${
                  active
                    ? "border-sky-500/60 bg-sky-500/10"
                    : "border-slate-800 bg-slate-950/40 hover:border-slate-700 hover:bg-slate-900/60"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="mono text-xs text-slate-200">{item.id}</span>
                  <span
                    className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${
                      item.firmado
                        ? "bg-emerald-500/15 text-emerald-300"
                        : "bg-amber-500/15 text-amber-300"
                    }`}
                  >
                    {item.firmado ? "firmado" : "pendiente"}
                  </span>
                </div>
                <p className="mt-1 truncate text-xs text-slate-400">{item.video}</p>
                <p className="mt-1 text-[11px] text-slate-500">
                  {item.categoria ? item.categoria.replaceAll("_", " ") : "sin categoría"} ·{" "}
                  {item.generado ?? "—"}
                </p>
              </button>
            );
          })}
        </div>
      </aside>

      <section className="card p-5 sm:p-6">
        {error && (
          <p className="mb-4 rounded-xl border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-sm text-rose-200">
            {error}
          </p>
        )}
        {success && (
          <p className="mb-4 rounded-xl border border-emerald-500/40 bg-emerald-500/10 px-3 py-2 text-sm text-emerald-200">
            {success}
          </p>
        )}

        {!selectedId && !loadingCases && (
          <div className="rounded-2xl border border-dashed border-slate-800 p-8 text-center text-sm text-slate-500">
            Selecciona un expediente para ver su evidencia y firmarlo.
          </div>
        )}

        {waitingDetail(loadingDetail) && <p className="text-sm text-slate-400">Cargando expediente…</p>}

        {detail && expediente && (
          <div className="space-y-5">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h2 className="text-xl font-semibold text-white">Expediente {detail.id}</h2>
                <p className="mt-1 text-xs text-slate-500">
                  {video} · generado {textField(generado)}
                </p>
              </div>
              <span
                className={`rounded-full px-3 py-1 text-xs font-medium ${
                  decisionHumana
                    ? "bg-emerald-500/15 text-emerald-300"
                    : "bg-amber-500/15 text-amber-300"
                }`}
              >
                {decisionHumana ? `firmado (${decisionHumana})` : "pendiente de firma"}
              </span>
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <div className="rounded-xl border border-slate-800 bg-slate-950/50 p-3">
                <p className="text-[11px] uppercase tracking-wider text-slate-500">Categoría</p>
                <p className="mt-1 text-sm text-slate-100">
                  {categoria ? categoria.replaceAll("_", " ") : "No determinada"}
                </p>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-950/50 p-3">
                <p className="text-[11px] uppercase tracking-wider text-slate-500">
                  Decisión humana
                </p>
                <p className="mt-1 text-sm text-slate-100">
                  {decisionHumana ?? "—"}
                  {aprobadoPor ? ` · ${aprobadoPor}` : ""}
                </p>
                {firmadoEn && <p className="mt-1 text-[11px] text-slate-500">{firmadoEn}</p>}
              </div>
            </div>

            <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-4">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-amber-300">
                Sanción propuesta
              </p>
              <p className="mt-1.5 text-sm leading-relaxed text-amber-50">{sancion}</p>
            </div>

            {resumen && (
              <div>
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                  Observación del modelo de visión
                </h3>
                <p className="mt-1.5 text-sm leading-relaxed text-slate-200">{resumen}</p>
              </div>
            )}

            {(selected?.has_pdf || selected?.has_strip) && (
              <div className="flex flex-wrap gap-2">
                {selected?.has_pdf && (
                  <button
                    type="button"
                    onClick={handleDownloadPdf}
                    disabled={pdfBusy}
                    className="rounded-xl border border-slate-700 px-3 py-2 text-sm font-medium text-slate-200 hover:border-slate-500 hover:bg-slate-800/60 disabled:opacity-50"
                  >
                    {pdfBusy ? "Descargando PDF…" : "Descargar expediente PDF"}
                  </button>
                )}
              </div>
            )}

            {selected?.has_strip && (
              <div>
                <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-400">
                  Tira de fotogramas con evidencia
                </h3>
                {stripFailed && (
                  <p className="text-xs text-slate-500">No se pudo cargar la tira de fotogramas.</p>
                )}
                {!stripUrl && !stripFailed && (
                  <p className="text-xs text-slate-500">Cargando tira de fotogramas…</p>
                )}
                {stripUrl && (
                  <img
                    src={stripUrl}
                    alt={`Tira de fotogramas del expediente ${detail.id}`}
                    className="w-full rounded-xl border border-slate-800 bg-slate-950/60"
                  />
                )}
              </div>
            )}

            {decisionHumana && queCambio.length > 0 && (
              <div>
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                  Qué cambió respecto a la propuesta automática
                </h3>
                <ul className="mt-1.5 list-disc space-y-1 pl-5 text-sm text-slate-300">
                  {queCambio.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              </div>
            )}

            <form className="rounded-2xl border border-slate-800 bg-slate-950/50 p-4" onSubmit={handleSign}>
              <h3 className="text-sm font-semibold text-white">Firma humana</h3>
              <p className="mt-1 text-xs text-slate-500">
                Sin firma el expediente es una propuesta automática. Corregir la sanción queda
                registrado como delta.
              </p>
              <div className="mt-3 grid gap-3 sm:grid-cols-2">
                <label className="block text-xs text-slate-400">
                  Decisión
                  <select
                    className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950/70 px-2 py-2 text-sm text-slate-100"
                    value={decision}
                    onChange={(event) => setDecision(event.target.value as SignDecision)}
                  >
                    <option value="approve">approve · apruebo tal cual</option>
                    <option value="reject">reject · devuelvo</option>
                    <option value="edit">edit · corrijo la sanción</option>
                  </select>
                </label>
                <label className="block text-xs text-slate-400">
                  Firmado por
                  <input
                    className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950/70 px-2 py-2 text-sm text-slate-100"
                    value={firmadoPor}
                    onChange={(event) => setFirmadoPor(event.target.value)}
                    placeholder="Nombre del comisario"
                  />
                </label>
                {decision === "edit" && (
                  <label className="block text-xs text-slate-400 sm:col-span-2">
                    Sanción corregida
                    <input
                      className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950/70 px-2 py-2 text-sm text-slate-100"
                      value={sancionCorregida}
                      onChange={(event) => setSancionCorregida(event.target.value)}
                      placeholder="Ej.: No procede sanción (incidente de carrera)"
                    />
                  </label>
                )}
                <label className="block text-xs text-slate-400 sm:col-span-2">
                  Comentario (opcional)
                  <textarea
                    className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950/70 px-2 py-2 text-sm text-slate-100"
                    rows={2}
                    value={comentario}
                    onChange={(event) => setComentario(event.target.value)}
                  />
                </label>
              </div>
              <button
                type="submit"
                disabled={signing}
                className="mt-3 rounded-xl bg-emerald-500 px-4 py-2.5 text-sm font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-50"
              >
                {signing ? "Firmando…" : decisionHumana ? "Volver a firmar" : "Firmar expediente"}
              </button>
            </form>
          </div>
        )}
      </section>
    </div>
  );
}

function waitingDetail(loadingDetail: boolean): boolean {
  return loadingDetail;
}
