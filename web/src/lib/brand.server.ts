import "server-only";

import { publicInstance } from "@/i18n/server";

import { type Brand, resolveBrand } from "./brand";

/** The instance's identity, for server components (one fetch per request, shared with the language). */
export const getBrand = async (): Promise<Brand> => resolveBrand((await publicInstance())?.brand);
