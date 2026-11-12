import { answerForButton } from "./answers";

describe("answerForButton", () => {
  it.each([
    ["going", "going"],
    ["maybe", "maybe"],
    ["not_going", "not_going"],
  ])("button %s answers %s", (id, choice) => {
    expect(answerForButton(id)).toBe(choice);
  });

  it.each(["expo.modules.notifications.actions.DEFAULT", "", "decline"])("%j is not an answer", (id) => {
    expect(answerForButton(id)).toBeNull();
  });
});
