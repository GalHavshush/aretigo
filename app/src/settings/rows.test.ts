import { studioCounts } from "./rows";

test("archived class types are not counted, weekly classes all are", () => {
  const types = [{ archived_at: null }, { archived_at: "2026-10-01T00:00:00Z" }, { archived_at: null }];
  expect(studioCounts(types, [1, 2, 3])).toEqual({ types: 2, weekly: 3 });
  expect(studioCounts([], [])).toEqual({ types: 0, weekly: 0 });
});
