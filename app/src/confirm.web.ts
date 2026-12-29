import type { Ask } from "./confirm";
import { colors, radius, space, type } from "./theme/tokens";

// `light-dark()` follows the page's `color-scheme`, which `use-preference.tsx` sets.
const pair = (name: keyof typeof colors.light) => `light-dark(${colors.light[name]}, ${colors.dark[name]})`;
// Both faces: the browser takes the second for the letters the first does not have (Hebrew).
const face = (weight: string) => `font-family: Figtree_${weight}, Heebo_${weight}, sans-serif`;

const CSS = `
dialog.ask { box-sizing: border-box; width: min(340px, calc(100vw - ${space.xxl * 2}px)); padding: ${space.xl}px;
  border: 1px solid ${pair("border")}; border-radius: ${radius.lg}px; background: ${pair("surface")}; color: ${pair("text")} }
dialog.ask::backdrop { background: rgba(0, 0, 0, 0.5) }
dialog.ask h2 { margin: 0 0 ${space.sm}px; ${face("700Bold")}; font-weight: normal; font-size: ${type.title.fontSize}px; line-height: ${type.title.lineHeight}px }
dialog.ask p { margin: 0 0 ${space.xl}px; ${face("400Regular")}; font-size: ${type.body.fontSize}px; line-height: ${type.body.lineHeight}px; color: ${pair("textMuted")} }
dialog.ask div { display: flex; gap: ${space.sm}px }
dialog.ask button { flex: 1; min-height: 44px; padding: ${space.sm}px; border: 0; border-radius: ${radius.md}px; cursor: pointer;
  ${face("700Bold")}; font-size: 15px; background: ${pair("secondary")}; color: ${pair("text")} }
dialog.ask button.yes { background: ${pair("accent")}; color: ${pair("onAccent")} }
dialog.ask button.danger { background: ${pair("danger")}; color: ${pair("background")} }`;

/**
 * The browser's own `<dialog>`: it opens above everything, the app's sheets included, keeps the
 * keyboard inside, and closes with Esc, which means no. Built by hand rather than in React, so it
 * can be asked for from any function, as `Alert.alert` is on a phone.
 */
export function confirm({ title, message, confirm, cancel, danger }: Ask): Promise<boolean> {
  const add = (parent: Element, tag: string, text = "") => {
    const child = parent.appendChild(document.createElement(tag));
    child.textContent = text; // never as HTML: names people typed are part of it
    return child;
  };
  const dialog = document.body.appendChild(document.createElement("dialog"));
  dialog.className = "ask";
  dialog.setAttribute("role", "alertdialog");
  add(dialog, "style", CSS);
  const heading = add(dialog, "h2", title);
  const body = add(dialog, "p", message);
  heading.id = "ask-title";
  body.id = "ask-body";
  dialog.setAttribute("aria-labelledby", heading.id);
  dialog.setAttribute("aria-describedby", body.id);

  const buttons = add(dialog, "div");
  if (cancel) add(buttons, "button", cancel).addEventListener("click", () => dialog.close()); // first, so it has the focus
  const yes = add(buttons, "button", confirm);
  yes.className = danger ? "yes danger" : "yes";
  yes.addEventListener("click", () => dialog.close("yes"));

  // Esc closes the box when the key goes down. A sheet under it would close when the key comes up.
  dialog.addEventListener("cancel", () =>
    window.addEventListener("keyup", (event) => event.stopPropagation(), { capture: true, once: true }),
  );

  return new Promise((resolve) => {
    dialog.addEventListener("close", () => {
      dialog.remove();
      resolve(dialog.returnValue === "yes");
    });
    dialog.showModal();
  });
}
