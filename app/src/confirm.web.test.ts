import { confirm } from "./confirm.web";

const ask = { title: "Remove <b>Dana</b>?", message: "You can add them back.", confirm: "Remove", cancel: "Cancel", danger: true };
const press = (name: string) => [...document.querySelectorAll("button")].find((b) => b.textContent === name)!.click();

// jsdom has <dialog> without its methods; this is the part of them we use.
beforeAll(() => {
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true;
  };
  HTMLDialogElement.prototype.close = function (value?: string) {
    if (value !== undefined) this.returnValue = value;
    this.dispatchEvent(new Event("close"));
  };
});

test("only the button that says what it does means yes", async () => {
  const yes = confirm(ask);
  press("Remove");
  expect(await yes).toBe(true);

  const no = confirm(ask);
  press("Cancel");
  expect(await no).toBe(false);

  const esc = confirm(ask);
  document.querySelector("dialog")!.close(); // what the browser does on Esc
  expect(await esc).toBe(false);
  expect(document.querySelector("dialog")).toBeNull(); // nothing is left behind
});

test("a name is shown as text, never run as HTML", () => {
  void confirm(ask);
  expect(document.querySelector("h2")!.textContent).toBe("Remove <b>Dana</b>?");
  expect(document.querySelector("h2 b")).toBeNull();
  press("Cancel");
});

test("Esc closes only the box, not the sheet under it", async () => {
  const sheet = jest.fn(); // React Native Web's Modal closes on this very event
  document.addEventListener("keyup", sheet);
  const release = () => document.body.dispatchEvent(new KeyboardEvent("keyup", { key: "Escape", bubbles: true }));

  const answer = confirm(ask);
  document.querySelector("dialog")!.dispatchEvent(new Event("cancel"));
  document.querySelector("dialog")!.close();
  release();
  expect(await answer).toBe(false);
  expect(sheet).not.toHaveBeenCalled();
  release(); // the next Esc is the sheet's again
  expect(sheet).toHaveBeenCalledTimes(1);
});

test("a message without a choice has one button", async () => {
  const read = confirm({ title: "Could not leave", message: "You teach a class.", confirm: "OK" });
  expect(document.querySelectorAll("button")).toHaveLength(1);
  press("OK");
  await read;
});
