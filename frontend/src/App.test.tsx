import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import App from "./App";

function drawOnCanvas(canvas: HTMLElement) {
  fireEvent.pointerDown(canvas, { pointerId: 1, pointerType: "mouse", button: 0, clientX: 40, clientY: 40 });
  fireEvent.pointerMove(canvas, { pointerId: 1, pointerType: "mouse", clientX: 120, clientY: 160 });
  fireEvent.pointerUp(canvas, { pointerId: 1, pointerType: "mouse" });
}

describe("Digit collection workflow", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders assigned digit, canvas, Erase, and Validate, and prevents empty submission", async () => {
    const fetchMock = vi.fn().mockResolvedValueOnce(
      new Response(JSON.stringify({ digit: 7 }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      })
    );
    vi.stubGlobal("fetch", fetchMock);

    render(<App />);

    expect(await screen.findByText("7")).toBeInTheDocument();
    expect(screen.getByTestId("drawing-canvas")).toBeInTheDocument();

    const eraseButton = screen.getByRole("button", { name: "Erase" });
    const validateButton = screen.getByRole("button", { name: "Validate" });

    expect(eraseButton).toBeEnabled();
    expect(validateButton).toBeDisabled();

    fireEvent.click(validateButton);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("erases drawing and prevents multiple simultaneous submissions", async () => {
    let resolveSubmit!: (value: Response) => void;
    const pendingSubmit = new Promise<Response>((resolve) => {
      resolveSubmit = resolve;
    });

    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ digit: 3 }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        })
      )
      .mockReturnValueOnce(pendingSubmit)
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ digit: 9 }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        })
      );
    vi.stubGlobal("fetch", fetchMock);

    render(<App />);
    expect(await screen.findByText("3")).toBeInTheDocument();

    const canvas = screen.getByTestId("drawing-canvas");
    const eraseButton = screen.getByRole("button", { name: "Erase" });
    const validateButton = screen.getByRole("button", { name: "Validate" });

    drawOnCanvas(canvas);
    expect(validateButton).toBeEnabled();

    fireEvent.click(eraseButton);
    expect(validateButton).toBeDisabled();

    drawOnCanvas(canvas);
    expect(validateButton).toBeEnabled();

    fireEvent.click(validateButton);
    fireEvent.click(validateButton);

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledTimes(2);
    });
    expect(screen.getByRole("button", { name: "Saving..." })).toBeDisabled();

    resolveSubmit(
      new Response(
        JSON.stringify({ id: "550e8400-e29b-41d4-a716-446655440000", label: 3, status: "collected" }),
        { status: 201, headers: { "Content-Type": "application/json" } }
      )
    );

    expect(await screen.findByText("9")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Validate" })).toBeDisabled();
  });

  it("preserves current drawing when submission fails", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ digit: 4 }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        })
      )
      .mockResolvedValueOnce(new Response("Server Error", { status: 500 }));
    vi.stubGlobal("fetch", fetchMock);

    render(<App />);
    expect(await screen.findByText("4")).toBeInTheDocument();

    const canvas = screen.getByTestId("drawing-canvas");
    const validateButton = screen.getByRole("button", { name: "Validate" });

    drawOnCanvas(canvas);
    fireEvent.click(validateButton);

    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Validate" })).toBeEnabled();
    });
    expect(screen.getByText("4")).toBeInTheDocument();
  });

  it("displays a fallback digit when next-digit API is unavailable", async () => {
    const fetchMock = vi.fn().mockResolvedValueOnce(new Response("Not Found", { status: 404 }));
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
