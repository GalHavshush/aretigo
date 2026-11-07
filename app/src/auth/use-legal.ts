import { useCallback, useEffect, useState } from "react";
import { Linking } from "react-native";

import { api } from "@/api/client";
import type { components } from "@/api/schema";

export type Legal = components["schemas"]["LegalOut"];

/**
 * Where the user agreement and the privacy policy are (online, one source of truth) and the version
 * the API currently wants accepted. `legal` is null while loading and when the API cannot say (`failed`).
 */
export function useLegal() {
  const [legal, setLegal] = useState<Legal | null>(null);
  const [failed, setFailed] = useState(false);
  const load = useCallback(async () => {
    setLegal(null);
    setFailed(false);
    try {
      const { data } = await api.GET("/legal");
      setLegal(data ?? null);
      setFailed(!data);
    } catch {
      setFailed(true);
    }
  }, []);
  useEffect(() => {
    void load();
  }, [load]);
  return { legal, failed, reload: load };
}

/** Opens one of the pages in the phone's browser; a phone that cannot is simply left as it is. */
export const openPage = (url: string) => void Linking.openURL(url).catch(() => {});
