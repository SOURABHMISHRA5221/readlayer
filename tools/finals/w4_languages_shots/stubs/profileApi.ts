// Harness stub for apps/web/src/lib/profileApi.ts: what GET /v1/me/profile returns for the
// language chooser (the offer list comes from the API's own `on_offer(True)`, see shots.py).
declare global {
  interface Window {
    __OFFER: { code: string; name: string; native: string; beta: boolean }[];
    __THINK: string | null;
  }
}

export const profileApi = {
  profile: async () => ({
    languages: window.__OFFER,
    settings: { language: window.__THINK ?? "en", script: "native", think_language: window.__THINK },
  }),
  settings: async (changes: Record<string, unknown>) => changes,
};
