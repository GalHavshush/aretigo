import { registerPushToken, unregisterPushToken, type RegisterDeps, type UnregisterDeps } from "./register";

function deps(over: Partial<RegisterDeps> = {}): RegisterDeps & { calls: string[] } {
  const calls: string[] = [];
  return {
    isDevice: true,
    projectId: "project-1",
    platform: "ios",
    getToken: async (projectId) => {
      calls.push(`token:${projectId}`);
      return "ExponentPushToken[abc]";
    },
    put: async (token, platform) => {
      calls.push(`put:${token}:${platform}`);
      return true;
    },
    remember: async (token) => {
      calls.push(`remember:${token}`);
    },
    ...over,
    calls,
  };
}

test("on a phone with a project id the token is fetched, sent to the server and remembered", async () => {
  const d = deps();

  expect(await registerPushToken(d)).toBe("registered");
  expect(d.calls).toEqual(["token:project-1", "put:ExponentPushToken[abc]:ios", "remember:ExponentPushToken[abc]"]);
});

test("a simulator, or an app without a project id yet, does nothing", async () => {
  for (const over of [{ isDevice: false }, { projectId: undefined }]) {
    const d = deps(over);
    expect(await registerPushToken(d)).toBe("skipped");
    expect(d.calls).toEqual([]);
  }
});

test("Expo refusing a token (no push rights for this build) is a failure, not a crash", async () => {
  const d = deps({
    getToken: async () => {
      throw new Error("no aps-environment entitlement");
    },
  });

  expect(await registerPushToken(d)).toBe("failed");
  expect(d.calls).toEqual([]);
});

test("a server that says no, or cannot be reached, is a failure and the token is not remembered", async () => {
  const refused = deps({ put: async () => false });
  const unreachable = deps({
    put: async () => {
      throw new Error("network");
    },
  });

  expect(await registerPushToken(refused)).toBe("failed");
  expect(await registerPushToken(unreachable)).toBe("failed");
  expect(refused.calls.some((c) => c.startsWith("remember"))).toBe(false);
  expect(unreachable.calls.some((c) => c.startsWith("remember"))).toBe(false);
});

function unregisterDeps(over: Partial<UnregisterDeps> = {}) {
  const calls: string[] = [];
  const d: UnregisterDeps = {
    recall: async () => "ExponentPushToken[abc]",
    remove: async (token) => {
      calls.push(`remove:${token}`);
    },
    forget: async () => {
      calls.push("forget");
    },
    ...over,
  };
  return { d, calls };
}

test("signing out tells the server to forget the remembered token, then forgets it here", async () => {
  const { d, calls } = unregisterDeps();

  await unregisterPushToken(d);

  expect(calls).toEqual(["remove:ExponentPushToken[abc]", "forget"]);
});

test("with no remembered token there is nothing to tell the server", async () => {
  const { d, calls } = unregisterDeps({ recall: async () => null });

  await unregisterPushToken(d);

  expect(calls).toEqual(["forget"]);
});

test("a server that cannot be reached never stops sign-out, and the token is still forgotten here", async () => {
  const { d, calls } = unregisterDeps({
    remove: async () => {
      throw new Error("network");
    },
  });

  await expect(unregisterPushToken(d)).resolves.toBeUndefined();
  expect(calls).toEqual(["forget"]);
});
