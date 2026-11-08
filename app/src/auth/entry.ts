// Where a signed-in person with no studio chosen belongs, kept apart from the layout so it can be tested.
//
// With no studio, the schedule tabs do not exist, so the router lands on whichever screen is left (the
// invitation screen, with no invitation). The chooser is the only page that makes sense, except for a link
// that carries a token: an invitation, a password reset or an email change opened on purpose stays where it is.

export const CHOOSER = "/select-studio";

const LINK_PATHS = ["/invite", "/reset-password", "/confirm-email"];

export function needsChooser(signedIn: boolean, hasStudio: boolean, pathname: string, hasToken: boolean): boolean {
  if (!signedIn || hasStudio || pathname === CHOOSER) return false;
  return !(hasToken && LINK_PATHS.includes(pathname));
}
