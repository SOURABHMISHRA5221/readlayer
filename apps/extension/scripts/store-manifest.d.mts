export type Manifest = Record<string, unknown>;
export const STORE_PERMISSIONS: string[];
export function storeManifest(manifest: Manifest): Manifest;
export function storeProblems(manifest: Manifest): string[];
