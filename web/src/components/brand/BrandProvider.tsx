"use client";

import { createContext, useContext } from "react";

import { type Brand, DEFAULT_BRAND } from "@/lib/brand";

const BrandContext = createContext<Brand>(DEFAULT_BRAND);

/** The instance's identity for client components; the root layout reads it on every request. Server components
 *  use `getBrand` (lib/brand.server.ts). */
export function BrandProvider({ brand, children }: { brand: Brand; children: React.ReactNode }) {
  return <BrandContext value={brand}>{children}</BrandContext>;
}

export const useBrand = () => useContext(BrandContext);
