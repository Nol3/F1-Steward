import regulation from "./demo/regulation.json";
import chat from "./demo/chat.json";
import cases from "./demo/cases.json";
import caseDetail from "./demo/case_detail.json";

import { DEMO_DELAY_MS, DEMO_MODE } from "./demoFlag";

/**
 * Modo demo pública: la build se hace con VITE_DEMO_MODE=1 y los datos salen de fixtures
 * precargados en el bundle (una consulta real ya calculada, una comparativa real ya calculada y un
 * expediente sintético). El backend FastAPI completo vive en el repo y no se expone con claves.
 */
export { DEMO_DELAY_MS, DEMO_MODE };

export const demoRegulation = regulation;
export const demoChat = chat;
export const demoCases = cases;
export const demoCaseDetail = caseDetail;
