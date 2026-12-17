import { client } from "./client";
import { demo } from "./demo";
import type { Api } from "./types";

export const isDemo = import.meta.env.VITE_DEMO === "true";
export const api: Api = isDemo ? demo : client;
export type * from "./types";
