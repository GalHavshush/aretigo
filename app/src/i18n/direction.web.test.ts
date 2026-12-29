const mockReload = jest.fn(() => Promise.resolve());
jest.mock("expo", () => ({ reloadAppAsync: () => mockReload() }));

const { alignTo, isRtlNow, matchDirection, startPage } = require("./direction") as typeof import("./direction");

beforeEach(() => {
  jest.clearAllMocks();
  startPage("en", false);
});

test("the page takes the language and its direction", () => {
  startPage("he", true);

  expect(document.documentElement.lang).toBe("he");
  expect(document.documentElement.dir).toBe("rtl");
  expect(isRtlNow()).toBe(true);
});

test("a first visit in Hebrew does not reload: the page was set before the first drawing", async () => {
  startPage("he", true);

  expect(await matchDirection(true)).toBe(false);
  expect(mockReload).not.toHaveBeenCalled();
});

test("changing the language reloads every time, there and back", async () => {
  expect(await matchDirection(true)).toBe(true);
  startPage("he", true);
  expect(await matchDirection(false)).toBe(true);
  startPage("en", false);
  expect(await matchDirection(true)).toBe(true);

  expect(mockReload).toHaveBeenCalledTimes(3);
});

test("a browser does not swap left and right", () => {
  startPage("he", true);

  expect([alignTo("ltr"), alignTo("rtl")]).toEqual(["left", "right"]);
});
