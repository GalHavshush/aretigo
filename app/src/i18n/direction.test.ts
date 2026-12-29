const mockReload = jest.fn(() => Promise.resolve());
const mockManager = { isRTL: false, allowRTL: jest.fn(), forceRTL: jest.fn() };
const mockStore: Record<string, string> = {};

jest.mock("expo", () => ({ reloadAppAsync: () => mockReload() }));
jest.mock("react-native", () => ({ I18nManager: mockManager, Platform: { OS: "ios" } }));
jest.mock("expo-secure-store", () => ({
  getItemAsync: async (k: string) => mockStore[k] ?? null,
  setItemAsync: async (k: string, v: string) => {
    mockStore[k] = v;
  },
}));

const { alignTo, matchDirection } = require("./direction") as typeof import("./direction");

beforeEach(() => {
  jest.clearAllMocks();
  mockManager.isRTL = false;
  for (const k of Object.keys(mockStore)) delete mockStore[k];
});

test("nothing happens when the direction already matches", async () => {
  expect(await matchDirection(false)).toBe(false);

  expect(mockReload).not.toHaveBeenCalled();
  expect(mockManager.forceRTL).not.toHaveBeenCalled();
});

test("a different direction is stored and the app restarts", async () => {
  expect(await matchDirection(true)).toBe(true);

  expect(mockManager.forceRTL).toHaveBeenCalledWith(true);
  expect(mockReload).toHaveBeenCalledTimes(1);
});

test("if the platform did not switch, it does not restart again after the reload", async () => {
  await matchDirection(true);

  expect(await matchDirection(true)).toBe(false); // same JS state a reload would read from disk
  expect(mockReload).toHaveBeenCalledTimes(1);
});

test("going back to left to right is a restart too", async () => {
  mockManager.isRTL = true;

  expect(await matchDirection(false)).toBe(true);
  expect(mockManager.forceRTL).toHaveBeenCalledWith(false);
});

test("a phone swaps left and right by itself in a right-to-left layout", () => {
  expect([alignTo("ltr"), alignTo("rtl")]).toEqual(["left", "right"]);

  mockManager.isRTL = true;
  expect([alignTo("ltr"), alignTo("rtl")]).toEqual(["right", "left"]);
});
