import { describe, expect, it } from "vitest";

import { isModelConfigured, isProfileComplete, pendingSetupTasks } from "./setup";

describe("isProfileComplete", () => {
  it("is true when at least one document exists and target roles are set", () => {
    expect(isProfileComplete(1, ["Solution Architect"])).toBe(true);
    expect(isProfileComplete(3, ["Cloud Architect", "SA"])).toBe(true);
  });

  it("is false when there are no documents", () => {
    expect(isProfileComplete(0, ["Solution Architect"])).toBe(false);
  });

  it("is false when there are no target roles", () => {
    expect(isProfileComplete(2, [])).toBe(false);
  });

  it("is false when both documents and target roles are empty", () => {
    expect(isProfileComplete(0, [])).toBe(false);
  });
});

describe("isModelConfigured", () => {
  it("is false for the no-op fake provider", () => {
    expect(isModelConfigured("fake")).toBe(false);
  });

  it("is true for a real provider", () => {
    expect(isModelConfigured("ollama")).toBe(true);
    expect(isModelConfigured("gemini")).toBe(true);
  });

  it("is false for an empty provider", () => {
    expect(isModelConfigured("")).toBe(false);
  });
});

describe("pendingSetupTasks", () => {
  it("returns no tasks when everything is set up", () => {
    const tasks = pendingSetupTasks({
      profileComplete: true,
      modelConfigured: true,
      gmailConnected: true,
    });
    expect(tasks).toEqual([]);
  });

  it("includes a profile task when the profile is incomplete", () => {
    const tasks = pendingSetupTasks({
      profileComplete: false,
      modelConfigured: true,
      gmailConnected: true,
    });
    expect(tasks.map((t) => t.id)).toEqual(["profile"]);
    expect(tasks[0]?.ctaHref).toBe("/setup");
  });

  it("includes a model task when on the fake provider", () => {
    const tasks = pendingSetupTasks({
      profileComplete: true,
      modelConfigured: false,
      gmailConnected: true,
    });
    expect(tasks.map((t) => t.id)).toEqual(["model"]);
    expect(tasks[0]?.ctaHref).toBe("/settings");
  });

  it("includes a gmail task when Gmail is not connected", () => {
    const tasks = pendingSetupTasks({
      profileComplete: true,
      modelConfigured: true,
      gmailConnected: false,
    });
    expect(tasks.map((t) => t.id)).toEqual(["gmail"]);
  });

  it("lists all three in priority order when nothing is set up", () => {
    const tasks = pendingSetupTasks({
      profileComplete: false,
      modelConfigured: false,
      gmailConnected: false,
    });
    expect(tasks.map((t) => t.id)).toEqual(["profile", "model", "gmail"]);
  });
});
