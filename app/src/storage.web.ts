import type { Store } from "./storage";

// A browser has no secure storage. Reading `sessionStorage` or `localStorage` throws when the person
// has blocked site data, so it happens inside the async functions, where it becomes a rejection.
const browser = (area: () => Storage): Store => ({
  get: async (key) => area().getItem(key),
  set: async (key, value) => area().setItem(key, value),
  remove: async (key) => area().removeItem(key),
});

// The login lives as long as its tab. Each tab has its own on purpose: two tabs sharing one refresh
// token would trip the server's reuse detection, which signs the person out everywhere.
// ponytail: a script injected into the page could read these, accepted for a demo with made-up
// people; a real web product would keep the refresh token in an httpOnly cookie.
export const login = browser(() => sessionStorage);
export const preferences = browser(() => localStorage);
