import { leaveMessage, leaveOutcome } from "./leave-studio";

const t = ((key: string) => key) as never;

describe("leaveOutcome", () => {
  it("names each refusal", () => {
    expect(leaveOutcome(409, "last_owner")).toBe("lastOwner");
    expect(leaveOutcome(409, "coach_has_upcoming_classes")).toBe("coachBusy");
    expect(leaveOutcome(403, "demo_account")).toBe("demo");
  });
  it("calls anything else an error", () => {
    expect(leaveOutcome(409, "other")).toBe("error");
    expect(leaveOutcome(403, "not_a_member")).toBe("error");
    expect(leaveOutcome(500, undefined)).toBe("error");
  });
});

describe("leaveMessage", () => {
  it("has no message when it worked", () => {
    expect(leaveMessage(t, "ok")).toBeNull();
  });
  it("words each failure", () => {
    expect(leaveMessage(t, "lastOwner")).toBe("leave.lastOwner");
    expect(leaveMessage(t, "coachBusy")).toBe("leave.coachBusy");
    expect(leaveMessage(t, "demo")).toBe("common.demoAccount");
    expect(leaveMessage(t, "unreachable")).toBe("common.cantReach");
    expect(leaveMessage(t, "error")).toBe("common.wentWrong");
  });
});
