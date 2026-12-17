// Banderas de demo aisladas de los datos: el shell de la app solo importa esto,
// de modo que los paneles (y sus fixtures) se cargan de forma perezosa al abrir cada pestaña.
export const DEMO_MODE = (import.meta.env.VITE_DEMO_MODE as string | undefined) === "1";
export const DEMO_DELAY_MS = 450;
