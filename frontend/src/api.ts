import {
  DEMO_DELAY_MS,
  DEMO_MODE,
  demoCaseDetail,
  demoCases,
  demoChat,
  demoRegulation,
} from "./demoData";

export const API_URL = (
  (import.meta.env.VITE_API_URL as string | undefined) ?? "http://127.0.0.1:8077"
).replace(/\/$/, "");

function wait(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

let demoCaseState = structuredClone(demoCaseDetail) as CaseDetail;
let demoCaseSummary = structuredClone(demoCases[0]) as CaseSummary;
const API_KEY = ((import.meta.env.VITE_API_KEY as string | undefined) ?? "").trim();

export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

function withAuth(extra: Record<string, string> = {}): Record<string, string> {
  return API_KEY ? { ...extra, "X-API-Key": API_KEY } : extra;
}

async function errorMessage(res: Response): Promise<string> {
  try {
    const data = (await res.json()) as { detail?: unknown; errors?: unknown };
    if (typeof data.detail === "string") return data.detail;
    return JSON.stringify(data);
  } catch {
    return `${res.status} ${res.statusText}`;
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = withAuth({ ...((init.headers as Record<string, string> | undefined) ?? {}) });
  if (init.body && !headers["Content-Type"]) headers["Content-Type"] = "application/json";
  const res = await fetch(`${API_URL}${path}`, { ...init, headers });
  if (!res.ok) throw new ApiError(res.status, await errorMessage(res));
  return (await res.json()) as T;
}

export async function fetchBlob(path: string): Promise<Blob> {
  if (DEMO_MODE && path.startsWith("/plots/")) {
    const filename = decodeURIComponent(path.split("/").pop() ?? "");
    const asset = `${import.meta.env.BASE_URL}demo/${encodeURIComponent(filename)}`;
    const res = await fetch(asset);
    if (!res.ok) throw new ApiError(res.status, `${res.status} ${res.statusText}`);
    return res.blob();
  }
  const res = await fetch(`${API_URL}${path}`, { headers: withAuth() });
  if (!res.ok) throw new ApiError(res.status, await errorMessage(res));
  return res.blob();
}

export function saveBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}

// --------------------------------------------------------------------------- //
// P1 · Reglamento
// --------------------------------------------------------------------------- //

export interface RegulationRequest {
  question: string;
  k?: number;
  year?: number;
  section?: string;
}

export interface CitationSource {
  citation: string;
  article: string | null;
  sub_article: string | null;
  title: string | null;
  year: number;
  section: string | null;
  page: number | null;
  score: number;
  doc_id: string;
  text: string;
}

export interface RegulationAnswer {
  answer: string;
  citations_ok: boolean;
  citations_valid: string[];
  citations_invalid: string[];
  sources: CitationSource[];
  model: string | null;
  cost_usd: number | null;
  retrieval_text: string | null;
  translated: boolean;
  trace_id: string | null;
  latency_ms: number | null;
}

export async function askRegulations(payload: RegulationRequest): Promise<RegulationAnswer> {
  if (DEMO_MODE) {
    await wait(DEMO_DELAY_MS);
    return structuredClone(demoRegulation) as unknown as RegulationAnswer;
  }
  return request<RegulationAnswer>("/regulations/ask", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

// --------------------------------------------------------------------------- //
// P2 · Race Engineer
// --------------------------------------------------------------------------- //

export interface PendingApproval {
  type?: string;
  question?: string;
  recommendation?: unknown;
  confidence?: unknown;
  reasoning?: string;
  options?: string[];
  [key: string]: unknown;
}

export interface CitationItem {
  article: string;
  status: "valid" | "invalid";
  verified: boolean;
  source_index: number | null;
  source: string | null;
  page: number | null;
  year: number | null;
  section: string | null;
  evidence: string | null;
  support: number | null;
  reason: string | null;
}

export interface ChatResponse {
  answer: string;
  intent: string;
  plot_paths: string[];
  sources: string[];
  citations: CitationItem[];
  strategy: Record<string, unknown> | null;
  pending_approval: PendingApproval | null;
  trace_id: string | null;
}

export async function sendChat(payload: {
  message: string;
  thread_id: string;
  user_id?: string;
}): Promise<ChatResponse> {
  if (DEMO_MODE) {
    await wait(DEMO_DELAY_MS);
    return structuredClone(demoChat) as unknown as ChatResponse;
  }
  return request<ChatResponse>("/chat", { method: "POST", body: JSON.stringify(payload) });
}

export async function approveChat(payload: {
  thread_id: string;
  decision: "approve" | "reject" | "edit";
  comment?: string;
}): Promise<ChatResponse> {
  if (DEMO_MODE) {
    await wait(DEMO_DELAY_MS);
    return structuredClone(demoChat) as unknown as ChatResponse;
  }
  return request<ChatResponse>("/approve", { method: "POST", body: JSON.stringify(payload) });
}

// --------------------------------------------------------------------------- //
// P3 · Steward forense
// --------------------------------------------------------------------------- //

export interface CaseSummary {
  id: string;
  video: string;
  categoria: string | null;
  sancion_propuesta: string | null;
  decision_humana: string | null;
  aprobado_por: string | null;
  firmado: boolean;
  firmado_en: string | null;
  generado: string | null;
  has_pdf: boolean;
  has_strip: boolean;
}

export interface CaseDetail {
  id: string;
  expediente: Record<string, unknown>;
}

export type SignDecision = "approve" | "reject" | "edit";

export interface SignPayload {
  decision: SignDecision;
  firmado_por: string;
  comentario?: string;
  sancion_corregida?: string;
}

export async function listCases(): Promise<CaseSummary[]> {
  if (DEMO_MODE) {
    await wait(250);
    return [structuredClone(demoCaseSummary)];
  }
  return request<CaseSummary[]>("/incidents/cases");
}

export async function getCase(id: string): Promise<CaseDetail> {
  if (DEMO_MODE) {
    await wait(250);
    return structuredClone(demoCaseState);
  }
  return request<CaseDetail>(`/incidents/${encodeURIComponent(id)}`);
}

export async function signCase(id: string, payload: SignPayload): Promise<CaseDetail> {
  if (DEMO_MODE) {
    await wait(DEMO_DELAY_MS);
    const expediente = demoCaseState.expediente;
    expediente.decision_humana = payload.decision;
    expediente.aprobado_por = payload.firmado_por;
    expediente.comentario_comisario = payload.comentario ?? null;
    if (payload.decision === "edit" && payload.sancion_corregida) {
      expediente.sancion_corregida = payload.sancion_corregida;
      expediente.que_cambio = [
        `Sanción corregida: ${payload.sancion_corregida}`,
      ];
    } else if (payload.decision === "reject") {
      expediente.que_cambio = ["Devuelto sin aprobar por el comisario (demo)."];
    } else {
      expediente.que_cambio = ["Aprobado tal cual (demo)."];
    }
    expediente.firmado_en = new Date().toISOString();
    demoCaseSummary = {
      ...demoCaseSummary,
      decision_humana: payload.decision,
      aprobado_por: payload.firmado_por,
      firmado: true,
      firmado_en: String(expediente.firmado_en),
    };
    return structuredClone(demoCaseState);
  }
  return request<CaseDetail>(`/incidents/${encodeURIComponent(id)}/sign`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function getCasePdf(id: string): Promise<Blob> {
  if (DEMO_MODE) throw new ApiError(404, "El PDF no se redistribuye en la demo pública");
  return fetchBlob(`/incidents/${encodeURIComponent(id)}/pdf`);
}

export async function getCaseStrip(id: string): Promise<Blob> {
  if (DEMO_MODE) {
    const res = await fetch(`${import.meta.env.BASE_URL}demo/tira_sintetica.png`);
    if (!res.ok) throw new ApiError(res.status, `${res.status} ${res.statusText}`);
    return res.blob();
  }
  return fetchBlob(`/incidents/${encodeURIComponent(id)}/strip`);
}

// --------------------------------------------------------------------------- //
// Jobs SSE (opcional; el workbench base consume casos precargados)
// --------------------------------------------------------------------------- //

export interface JobStreamEvent {
  event: string;
  data: Record<string, unknown>;
}

export async function streamJob(
  jobId: string,
  onEvent: (event: JobStreamEvent) => void,
): Promise<void> {
  const res = await fetch(`${API_URL}/incidents/jobs/${encodeURIComponent(jobId)}/stream`, {
    headers: withAuth({ Accept: "text/event-stream" }),
  });
  if (!res.ok) throw new ApiError(res.status, await errorMessage(res));
  const reader = res.body?.getReader();
  if (!reader) throw new Error("Streaming no soportado por este navegador");
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let idx = buffer.indexOf("\n\n");
    while (idx !== -1) {
      const raw = buffer.slice(0, idx);
      buffer = buffer.slice(idx + 2);
      let event = "message";
      const dataLines: string[] = [];
      for (const line of raw.split("\n")) {
        if (line.startsWith("event:")) event = line.slice(6).trim();
        else if (line.startsWith("data:")) dataLines.push(line.slice(5).trim());
      }
      if (dataLines.length) {
        let data: Record<string, unknown> = {};
        try {
          data = JSON.parse(dataLines.join("\n")) as Record<string, unknown>;
        } catch {
          data = { raw: dataLines.join("\n") };
        }
        onEvent({ event, data });
      }
      idx = buffer.indexOf("\n\n");
    }
  }
}

// --------------------------------------------------------------------------- //
// Triage deterministico (P1/P3): sin LLM, reglas + panel + FTS5
// --------------------------------------------------------------------------- //

export interface TriageCitation {
  chunk_id?: string | null;
  citation: string;
  article: string | null;
  section?: string | null;
  year?: number | null;
  page?: number | null;
  score?: number | null;
  seed?: string;
  text: string;
}

export interface TriageVote {
  agent: string;
  position: "PENALTY" | "NFA" | "REVIEW";
  rationale: string;
}

export interface TriageResult {
  incident_id: string;
  pack_hash: string;
  verdict: "PENALTY" | "NFA" | "REVIEW";
  symbolic_verdict: string;
  requires_human_review: boolean;
  human_signoff_required: boolean;
  title_used: boolean;
  rules_version: string;
  kinematics: Record<string, unknown>;
  predicates: Record<string, unknown>;
  rules: {
    rules_version?: string;
    fired_rules?: { rule_id: string; severity: string; rationale: string; references?: string[] }[];
    suggested_verdict?: string;
    n_rules_fired?: number;
  };
  panel: {
    mode?: string;
    votes?: TriageVote[];
    counts?: Record<string, number>;
    verdict?: string;
    consensus?: string;
    tie?: boolean;
    requires_human_review?: boolean;
  };
  similar: Record<string, unknown>[];
  query_seeds: string[];
  citations: TriageCitation[];
  citations_available: boolean;
  citations_note?: string | null;
  disclaimer: string;
}

export async function runTriage(
  pack: Record<string, unknown>,
  useTitlePrior = false,
): Promise<TriageResult> {
  if (DEMO_MODE) {
    await wait(DEMO_DELAY_MS);
    const { default: triageDemo } = await import("./demo/triage.json");
    const examples = (triageDemo.examples ?? []) as unknown as { pack: Record<string, unknown>; result: TriageResult }[];
    const match = examples.find((item) => item.pack.incident_id === pack.incident_id);
    if (match) return structuredClone(match.result);
    if (examples[0]) return structuredClone(examples[0].result);
    throw new ApiError(500, "Sin resultados de triaje precargados");
  }
  return request<TriageResult>("/incidents/triage", {
    method: "POST",
    body: JSON.stringify({ pack, use_title_prior: useTitlePrior }),
  });
}
