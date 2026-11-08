import { canSaveStudioName, studioMessage, studioOutcome, timezoneOptions, withBooking } from "./details";

const t = ((key: string) => key) as never;

test("a studio name can be saved when it is new and not blank", () => {
  expect(canSaveStudioName("  ", "Larkspur")).toBe(false);
  expect(canSaveStudioName(" Larkspur ", "Larkspur")).toBe(false);
  expect(canSaveStudioName("Larkspur Yoga", "Larkspur")).toBe(true);
});

test("the server's refusals get a name", () => {
  expect(studioOutcome(409, "booking_in_use")).toBe("bookingInUse");
  expect(studioOutcome(403, "insufficient_role")).toBe("forbidden");
  expect(studioOutcome(422, "invalid_timezone")).toBe("error");
  expect(studioOutcome(500, undefined)).toBe("error");
});

test("each outcome has words, and success has none", () => {
  expect(studioMessage(t, "ok")).toBeNull();
  expect(studioMessage(t, "bookingInUse")).toBe("studio.bookingInUse");
  expect(studioMessage(t, "forbidden")).toBe("studio.forbidden");
  expect(studioMessage(t, "unreachable")).toBe("common.cantReach");
  expect(studioMessage(t, "error")).toBe("common.wentWrong");
});

test("turning booking on or off keeps the other modules and never duplicates", () => {
  expect(withBooking([], true)).toEqual(["booking"]);
  expect(withBooking(["booking"], true)).toEqual(["booking"]);
  expect(withBooking(["booking", "x"], false)).toEqual(["x"]);
});

test("the current zone is always offered, once", () => {
  expect(timezoneOptions("Asia/Jerusalem").filter((o) => o.value === "Asia/Jerusalem")).toHaveLength(1);
  expect(timezoneOptions("Africa/Cairo")[0]).toEqual({ value: "Africa/Cairo", label: "Africa/Cairo" });
  expect(timezoneOptions("America/New_York").find((o) => o.value === "America/New_York")?.label).toBe("America/New York");
});
