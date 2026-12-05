import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import App from "./App";
import { getNextMilestone } from "./components/CommunityProgress";
import * as sound from "./utils/sound";

function drawOnCanvas(canvas: HTMLElement) {
  fireEvent.pointerDown(canvas, { pointerId: 1, pointerType: "mouse", button: 0, clientX: 40, clientY: 40 });
  fireEvent.pointerMove(canvas, { pointerId: 1, pointerType: "mouse", clientX: 120, clientY: 160 });
  fireEvent.pointerUp(canvas, { pointerId: 1, pointerType: "mouse" });
}

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("Digit collection workflow", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders assigned digit, canvas, Erase, Validate, progress ring, and impact message", async () => {
    const fetchMock = vi.fn((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/api/digits/next")) {
        return Promise.resolve(jsonResponse({ digit: 7 }));
      }
      if (url.endsWith("/api/stats")) {
        return Promise.resolve(jsonResponse({ total_samples: 1250, today_samples: 250 }));
      }
      return Promise.reject(new Error(`Unexpected URL: ${url}`));
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<App />);

    expect(await screen.findByText("7")).toBeInTheDocument();
    expect(screen.getByTestId("drawing-canvas")).toBeInTheDocument();
    expect(await screen.findByText("1,250 / 2,000")).toBeInTheDocument();
    expect(
      screen.getByText("Your contributions helped us collect 250 more handwriting samples today!")
    ).toBeInTheDocument();
    expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuemax", "2000");

    const eraseButton = screen.getByRole("button", { name: "Erase" });
    const validateButton = screen.getByRole("button", { name: "Validate" });

    expect(eraseButton).toBeEnabled();
    expect(validateButton).toBeDisabled();

    fireEvent.click(validateButton);
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("computes milestones across 1000, 2000, and 5000", () => {
    expect(getNextMilestone(0)).toBe(1000);
    expect(getNextMilestone(999)).toBe(1000);
    expect(getNextMilestone(1000)).toBe(2000);
    expect(getNextMilestone(2000)).toBe(5000);
    expect(getNextMilestone(5000)).toBe(10000);
  });

  it("erases drawing and prevents multiple simultaneous submissions", async () => {
    let resolveSubmit!: (value: Response) => void;
    const pendingSubmit = new Promise<Response>((resolve) => {
      resolveSubmit = resolve;
    });

    let postCount = 0;
    const fetchMock = vi.fn((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/api/digits/next")) {
        return Promise.resolve(jsonResponse({ digit: 3 }));
      }
      if (url.endsWith("/api/stats")) {
        return Promise.resolve(jsonResponse({ total_samples: 10, today_samples: 2 }));
      }
      if (url.endsWith("/api/samples")) {
        postCount += 1;
        return pendingSubmit;
      }
      return Promise.reject(new Error(`Unexpected URL: ${url}`));
    });
    vi.stubGlobal("fetch", fetchMock);

    const playSpy = vi.spyOn(sound, "playSubmitSound").mockImplementation(() => {});
    render(<App />);
    expect(await screen.findByText("3")).toBeInTheDocument();

    const frame = screen.getByTestId("canvas-frame");
    const canvas = screen.getByTestId("drawing-canvas");
    const eraseButton = screen.getByRole("button", { name: "Erase" });
    const validateButton = screen.getByRole("button", { name: "Validate" });

    expect(frame).toHaveAttribute("data-status", "idle");

    drawOnCanvas(canvas);
    expect(validateButton).toBeEnabled();

    fireEvent.click(eraseButton);
    expect(validateButton).toBeDisabled();

    drawOnCanvas(canvas);
    expect(validateButton).toBeEnabled();

    fireEvent.click(validateButton);
    fireEvent.click(validateButton);

    await waitFor(() => {
      expect(postCount).toBe(1);
    });
    expect(frame).toHaveAttribute("data-status", "submitting");
    expect(screen.getByRole("button", { name: "Saving..." })).toBeDisabled();

    resolveSubmit(
      jsonResponse(
        {
          id: "550e8400-e29b-41d4-a716-446655440000",
          label: 3,
          status: "collected",
          next_digit: 9,
        },
        201
      )
    );

    expect(await screen.findByText("9")).toBeInTheDocument();
    expect(playSpy).toHaveBeenCalledTimes(1);
    expect(frame).toHaveAttribute("data-status", "success");
    expect(postCount).toBe(1);
    expect(screen.getByRole("button", { name: "Validate" })).toBeDisabled();
  });

  it("preserves current drawing when submission fails", async () => {
    const fetchMock = vi.fn((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/api/digits/next")) {
        return Promise.resolve(jsonResponse({ digit: 4 }));
      }
      if (url.endsWith("/api/stats")) {
        return Promise.resolve(jsonResponse({ total_samples: 0, today_samples: 0 }));
      }
      if (url.endsWith("/api/samples")) {
        return Promise.resolve(new Response("Server Error", { status: 500 }));
      }
      return Promise.reject(new Error(`Unexpected URL: ${url}`));
    });
    vi.stubGlobal("fetch", fetchMock);

    const playSpy = vi.spyOn(sound, "playSubmitSound").mockImplementation(() => {});
    render(<App />);
    expect(await screen.findByText("4")).toBeInTheDocument();

    const canvas = screen.getByTestId("drawing-canvas");
    const validateButton = screen.getByRole("button", { name: "Validate" });

    drawOnCanvas(canvas);
    fireEvent.click(validateButton);

    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Validate" })).toBeEnabled();
    });
    expect(playSpy).not.toHaveBeenCalled();
    expect(screen.getByTestId("canvas-frame")).toHaveAttribute("data-status", "idle");
    expect(screen.getByText("4")).toBeInTheDocument();
  });

  it("displays a fallback digit when next-digit API is unavailable", async () => {
    const fetchMock = vi.fn(() => Promise.resolve(new Response("Not Found", { status: 404 })));
    vi.stubGlobal("fetch", fetchMock);

    render(<App />);

    await waitFor(() => {
      expect(screen.getByTestId("assigned-digit").textContent).toMatch(/^[0-9]$/);
    });

    const canvas = screen.getByTestId("drawing-canvas");
    drawOnCanvas(canvas);
    expect(screen.getByRole("button", { name: "Validate" })).toBeEnabled();
  });
});
