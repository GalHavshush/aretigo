import type { usePushSwitch as onPhone } from "./use-push-switch";

// A browser gets no push notifications: never loaded, so Settings leaves the row out.
export const usePushSwitch = (): ReturnType<typeof onPhone> => ({
  loaded: false,
  on: false,
  denied: false,
  toggle: async () => {},
});
