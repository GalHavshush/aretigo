import { routeForPush } from "./route";

const ID = "6b1c2d3e-0000-4000-8000-000000000001";

describe("routeForPush", () => {
  it.each(["waitlist_promoted", "class_cancelled", "class_moved", "class_reminder"])(
    "%s with one class opens that class",
    (type) => {
      expect(routeForPush({ type, session_id: ID })).toEqual({ pathname: "/session/[id]", params: { id: ID } });
    },
  );

  it("several classes open the schedule", () => {
    expect(routeForPush({ type: "class_moved", session_ids: [ID, "b"] })).toEqual({ pathname: "/" });
  });

  it("a report reminder opens the report form", () => {
    expect(routeForPush({ type: "report_due", session_id: ID })).toEqual({
      pathname: "/session/report/[id]",
      params: { id: ID },
    });
  });

  it.each([
    ["no data", undefined],
    ["null", null],
    ["a string", "class_moved"],
    ["an unknown type", { type: "new_thing", session_id: ID }],
    ["a class type without a class", { type: "class_moved" }],
    ["an empty list", { type: "class_moved", session_ids: [] }],
    ["a report reminder without a class", { type: "report_due" }],
    ["a non-string id", { type: "class_moved", session_id: 7 }],
  ])("ignores %s", (_name, data) => {
    expect(routeForPush(data)).toBeNull();
  });
});
