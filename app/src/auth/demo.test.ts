import { demoLogin } from "./demo";

test("a button of the website names a role and a language", () => {
  expect(demoLogin("?lang=en&demo=coach")).toEqual({ email: "priya@larkspur.example", password: "showcase-pass" });
  expect(demoLogin("?lang=he&demo=member")?.email).toBe("hila.cohen@example.org");
});

test("anything else asks for no login", () => {
  for (const search of ["", "?lang=en", "?demo=coach", "?lang=en&demo=admin", "?lang=fr&demo=owner"]) {
    expect(demoLogin(search)).toBeNull();
  }
});
