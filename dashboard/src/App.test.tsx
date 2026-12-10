import { fireEvent, render, screen } from "@testing-library/react";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";

const data = JSON.parse(readFileSync(resolve(__dirname, "../public/data/results.json"), "utf8"));

afterEach(() => vi.unstubAllGlobals());

const serve = (status: number, body: unknown) =>
  vi.stubGlobal("fetch", vi.fn(async () => ({ ok: status < 400, status, json: async () => body })));

describe("dashboard", () => {
  it("draws one square per undersized plant and every design", async () => {
    serve(200, data);
    render(<App />);
    expect(await screen.findByRole("list", { name: /one square per plant/ })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /Surrogate, shipped on its average error/ }));
    expect(await screen.findByText(/No slices, no shadow, no fallback/)).toBeTruthy();
  });

  it("recomputes the economics when the hours per room change", async () => {
    serve(200, data);
    render(<App />);
    const slider = await screen.findByRole("slider");
    fireEvent.change(slider, { target: { value: "1.5" } });
    expect(screen.getByText(/a year against calculating every room/)).toBeTruthy();
  });

  it("says what to run when there are no results, and offers a retry on errors", async () => {
    serve(404, {});
    const { unmount } = render(<App />);
    expect(await screen.findByText("No results yet")).toBeTruthy();
    unmount();
    serve(500, {});
    render(<App />);
    expect(await screen.findByRole("alert")).toBeTruthy();
  });
});
