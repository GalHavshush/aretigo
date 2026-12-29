import { login, preferences } from "./storage.web";

beforeEach(() => {
  sessionStorage.clear();
  localStorage.clear();
});

test("the login ends with its tab, a preference outlives it", async () => {
  await login.set("auth.refresh", "secret");
  await preferences.set("app.theme", "dark");
  expect(Object.keys(localStorage)).toEqual(["app.theme"]); // no token where another tab could find it
  expect(await login.get("auth.refresh")).toBe("secret");
  expect(await preferences.get("app.theme")).toBe("dark");
});

test("signing out leaves the preferences", async () => {
  await login.set("auth.refresh", "secret");
  await preferences.set("app.theme", "dark");
  await login.remove("auth.refresh");
  expect(await login.get("auth.refresh")).toBeNull();
  expect(await preferences.get("app.theme")).toBe("dark");
});

test("blocked site data is a rejection, not a crash", async () => {
  const blocked = jest.spyOn(window, "localStorage", "get").mockImplementation(() => {
    throw new Error("SecurityError");
  });
  await expect(preferences.get("app.theme")).rejects.toThrow("SecurityError");
  blocked.mockRestore();
});
