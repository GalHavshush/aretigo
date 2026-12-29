import { router } from "expo-router";

/** Back, or to the first page when nothing is behind this one: a browser can open or reload any address. */
export const goBack = () => (router.canGoBack() ? router.back() : router.replace("/"));
