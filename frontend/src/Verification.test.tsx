import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import App from "./App";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function swipeCard(
  card: HTMLElement,
  {
    startX,
    endX,
    pointerType = "mouse",
  }: { startX: number; endX: number; pointerType?: "mouse" | "touch" }
) {
  fireEvent.pointerDown(card, {
    pointerId: 1,
    pointerType,
    button: 0,
    clientX: startX,
    clientY: 100,
  });
  fireEvent.pointerMove(card, {
    pointerId: 1,
    pointerType,
    clientX: endX,
    clientY: 105,
  });
  fireEvent.pointerUp(card, {
    pointerId: 1,
    pointerType,
    clientX: endX,
    clientY: 105,
  });
}

describe("Data Verification interface", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    window.localStorage.clear();
  });

  it("defaults to Collection tab and switches cleanly to Data Verification and back", async () => {
    const fetchMock = vi.fn((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/api/digits/next")) {
        return Promise.resolve(jsonResponse({ digit: 5 }));
      }
      if (url.endsWith("/api/stats")) {
        return Promise.resolve(jsonResponse({ total_samples: 10, today_samples: 1 }));
      }
      if (url.endsWith("/api/verification/next")) {
        return Promise.resolve(
          jsonResponse({
            id: "sample-1",
            label: 7,
            image_url: "/api/samples/sample-1/image",
          })
        );
      }
      if (url.endsWith("/api/verification/stats")) {
        return Promise.resolve(
          jsonResponse({
            total_samples: 10,
            pending_samples: 4,
            approved_samples: 5,
            rejected_samples: 1,
          })
        );
      }
      return Promise.reject(new Error(`Unexpected URL: ${url}`));
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<App />);

    const collectionTab = screen.getByRole("tab", { name: "Collection" });
    const verificationTab = screen.getByRole("tab", { name: "Data Verification" });

    expect(collectionTab).toHaveAttribute("aria-selected", "true");
    expect(verificationTab).toHaveAttribute("aria-selected", "false");
    expect(await screen.findByText("5")).toBeInTheDocument();
    expect(screen.getByTestId("drawing-canvas")).toBeInTheDocument();

    fireEvent.click(verificationTab);
    expect(verificationTab).toHaveAttribute("aria-selected", "true");
    expect(collectionTab).toHaveAttribute("aria-selected", "false");

    expect(await screen.findByText("7")).toBeInTheDocument();
    const img = screen.getByAltText("Handwritten digit 7");
    expect(img).toHaveAttribute("src", "/api/samples/sample-1/image");
    expect(screen.queryByTestId("drawing-canvas")).not.toBeInTheDocument();

    fireEvent.click(collectionTab);
    expect(collectionTab).toHaveAttribute("aria-selected", "true");
    expect(await screen.findByTestId("drawing-canvas")).toBeInTheDocument();
  });

  it("approves and rejects via action buttons and loads next sample automatically", async () => {
    const samples = [
      { id: "s-1", label: 3, image_url: "/api/samples/s-1/image" },
      { id: "s-2", label: 8, image_url: "/api/samples/s-2/image" },
    ];
    let sampleIdx = 0;
    const decisions: Array<{ url: string; body: Record<string, unknown> }> = [];

    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/api/digits/next")) {
        return jsonResponse({ digit: 1 });
      }
      if (url.endsWith("/api/stats")) {
        return jsonResponse({ total_samples: 2, today_samples: 2 });
      }
      if (url.endsWith("/api/verification/next")) {
        if (sampleIdx < samples.length) {
          return jsonResponse(samples[sampleIdx++]);
        }
        return new Response(null, { status: 204 });
      }
      if (url.endsWith("/api/verification/stats")) {
        const remaining = Math.max(0, samples.length - decisions.length);
        return jsonResponse({
          total_samples: samples.length,
          pending_samples: remaining,
          approved_samples: decisions.filter((d) => d.body.decision === "approved").length,
          rejected_samples: decisions.filter((d) => d.body.decision === "rejected").length,
        });
      }
      if (url.includes("/api/verification/") && url.endsWith("/decision")) {
        decisions.push({ url, body: JSON.parse(String(init?.body)) });
        const sampleId = url.split("/")[3];
        return jsonResponse({
          id: sampleId,
          label: 3,
          verification_status: decisions[decisions.length - 1].body.decision,
          verified_at: "2026-12-06T12:00:00Z",
          verified_by: decisions[decisions.length - 1].body.reviewer_id ?? null,
        });
      }
      return Promise.reject(new Error(`Unexpected URL: ${url}`));
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<App />);
    fireEvent.click(screen.getByRole("tab", { name: "Data Verification" }));

    expect(await screen.findByText("3")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Approve" }));

    expect(await screen.findByText("8")).toBeInTheDocument();
    expect(decisions[0].url).toBe("/api/verification/s-1/decision");
    expect(decisions[0].body.decision).toBe("approved");
    expect(typeof decisions[0].body.reviewer_id).toBe("string");

    fireEvent.click(screen.getByRole("button", { name: "Reject" }));

    expect(await screen.findByText("No samples left to review.")).toBeInTheDocument();
    expect(decisions[1].url).toBe("/api/verification/s-2/decision");
    expect(decisions[1].body.decision).toBe("rejected");
  });

  it("supports mouse and touch swipe right (approve), swipe left (reject), and snap-back below threshold", async () => {
    const samples = [
      { id: "s-1", label: 4, image_url: "/api/samples/s-1/image" },
      { id: "s-2", label: 9, image_url: "/api/samples/s-2/image" },
    ];
    let sampleIdx = 0;
    const savedDecisions: string[] = [];

    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/api/digits/next")) {
        return jsonResponse({ digit: 0 });
      }
      if (url.endsWith("/api/stats")) {
        return jsonResponse({ total_samples: 2, today_samples: 2 });
      }
      if (url.endsWith("/api/verification/next")) {
        if (sampleIdx < samples.length) {
          return jsonResponse(samples[sampleIdx++]);
        }
        return new Response(null, { status: 204 });
      }
      if (url.endsWith("/api/verification/stats")) {
        const remaining = Math.max(0, samples.length - savedDecisions.length);
        return jsonResponse({
          total_samples: samples.length,
          pending_samples: remaining,
          approved_samples: savedDecisions.filter((d) => d === "approved").length,
          rejected_samples: savedDecisions.filter((d) => d === "rejected").length,
        });
      }
      if (url.endsWith("/decision")) {
        const parsed = JSON.parse(String(init?.body)) as { decision: string };
        savedDecisions.push(parsed.decision);
        return jsonResponse({
          id: "s",
          label: 4,
          verification_status: parsed.decision,
          verified_at: "2026-12-06T12:00:00Z",
          verified_by: null,
        });
      }
      return Promise.reject(new Error(`Unexpected URL: ${url}`));
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<App />);
    fireEvent.click(screen.getByRole("tab", { name: "Data Verification" }));

    const card = await screen.findByTestId("verification-card");

    // Small drag below threshold should show visual direction indicator then snap back without submitting.
    fireEvent.pointerDown(card, { pointerId: 1, pointerType: "mouse", button: 0, clientX: 100, clientY: 100 });
    fireEvent.pointerMove(card, { pointerId: 1, pointerType: "mouse", clientX: 130, clientY: 100 });
    expect(card).toHaveAttribute("data-swipe-direction", "approve");
    fireEvent.pointerUp(card, { pointerId: 1, pointerType: "mouse", clientX: 130, clientY: 100 });
    expect(card).toHaveAttribute("data-swipe-direction", "none");
    expect(savedDecisions).toEqual([]);

    // Full right swipe with mouse approves sample 1 and loads sample 2.
    swipeCard(card, { startX: 100, endX: 240, pointerType: "mouse" });
    expect(await screen.findByText("9")).toBeInTheDocument();
    expect(savedDecisions).toEqual(["approved"]);

    // Full left swipe with touch rejects sample 2 and finishes queue.
    const nextCard = screen.getByTestId("verification-card");
    fireEvent.pointerDown(nextCard, { pointerId: 2, pointerType: "touch", button: 0, clientX: 240, clientY: 100 });
    fireEvent.pointerMove(nextCard, { pointerId: 2, pointerType: "touch", clientX: 100, clientY: 100 });
    expect(nextCard).toHaveAttribute("data-swipe-direction", "reject");
    fireEvent.pointerUp(nextCard, { pointerId: 2, pointerType: "touch", clientX: 100, clientY: 100 });

    expect(await screen.findByText("No samples left to review.")).toBeInTheDocument();
    expect(savedDecisions).toEqual(["approved", "rejected"]);
  });

  it("preserves current sample on network error and handles 409 conflict by loading next sample", async () => {
    let attempt = 0;
    let nextCall = 0;

    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/api/digits/next")) {
        return jsonResponse({ digit: 2 });
      }
      if (url.endsWith("/api/stats")) {
        return jsonResponse({ total_samples: 5, today_samples: 5 });
      }
      if (url.endsWith("/api/verification/next")) {
        nextCall += 1;
        if (nextCall === 1) {
          return jsonResponse({ id: "s-err", label: 6, image_url: "/api/samples/s-err/image" });
        }
        return jsonResponse({ id: "s-next", label: 1, image_url: "/api/samples/s-next/image" });
      }
      if (url.endsWith("/api/verification/stats")) {
        return jsonResponse({
          total_samples: 5,
          pending_samples: 3,
          approved_samples: 2,
          rejected_samples: 0,
        });
      }
      if (url.endsWith("/api/verification/s-err/decision")) {
        attempt += 1;
        if (attempt === 1) {
          return new Response("Server Error", { status: 500 });
        }
        return jsonResponse({ detail: "Sample has already been approved." }, 409);
      }
      return Promise.reject(new Error(`Unexpected URL: ${url}`));
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<App />);
    fireEvent.click(screen.getByRole("tab", { name: "Data Verification" }));

    expect(await screen.findByText("6")).toBeInTheDocument();

    // Network failure keeps sample 6 on screen and shows alert.
    fireEvent.click(screen.getByRole("button", { name: "Approve" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Could not save decision. Please try again."
    );
    expect(screen.getByText("6")).toBeInTheDocument();
    expect(screen.getByAltText("Handwritten digit 6")).toBeInTheDocument();

    // Retry encounters 409 conflict (already reviewed by someone else) -> loads next sample cleanly.
    fireEvent.click(screen.getByRole("button", { name: "Approve" }));
    await waitFor(() => {
      expect(screen.getByText("1")).toBeInTheDocument();
    });
    expect(screen.getByRole("status")).toHaveTextContent(
      "Sample was already reviewed. Loading another sample."
    );
  });

  it("displays countdown progress ring toward 0 unverified and updates when new samples arrive", async () => {
    let totalSamples = 4;
    let pendingSamples = 2;
    let approvedSamples = 2;
    let nextCall = 0;

    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/api/digits/next")) {
        return jsonResponse({ digit: 0 });
      }
      if (url.endsWith("/api/stats")) {
        return jsonResponse({ total_samples: totalSamples, today_samples: totalSamples });
      }
      if (url.endsWith("/api/verification/stats")) {
        return jsonResponse({
          total_samples: totalSamples,
          pending_samples: pendingSamples,
          approved_samples: approvedSamples,
          rejected_samples: 0,
        });
      }
      if (url.endsWith("/api/verification/next")) {
        nextCall += 1;
        if (nextCall === 1) {
          return jsonResponse({ id: "v-1", label: 4, image_url: "/api/samples/v-1/image" });
        }
        if (nextCall === 2) {
          return jsonResponse({ id: "v-2", label: 9, image_url: "/api/samples/v-2/image" });
        }
        return new Response(null, { status: 204 });
      }
      if (url.endsWith("/decision")) {
        pendingSamples = Math.max(0, pendingSamples - 1);
        approvedSamples += 1;
        // Simulate another contributor collecting a new digit on the second review.
        if (nextCall === 1) {
          totalSamples += 1;
          pendingSamples += 1;
        }
        return jsonResponse({
          id: "v",
          label: 4,
          verification_status: "approved",
          verified_at: "2026-12-06T12:00:00Z",
          verified_by: null,
        });
      }
      return Promise.reject(new Error(`Unexpected URL: ${url}`));
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<App />);
    fireEvent.click(screen.getByRole("tab", { name: "Data Verification" }));

    expect(await screen.findByTestId("verification-counter")).toHaveTextContent("2 / 4");
    expect(screen.getByText("50%")).toBeInTheDocument();
    expect(screen.getByText("Goal: 0 unverified")).toBeInTheDocument();
    const ring = screen.getByRole("progressbar", { name: "Remaining unverified samples" });
    expect(ring).toHaveAttribute("aria-valuenow", "2");
    expect(ring).toHaveAttribute("aria-valuemax", "4");

    // Approve first sample while a new digit is collected -> counter reflects server truth (2 / 5).
    fireEvent.click(screen.getByRole("button", { name: "Approve" }));
    expect(await screen.findByTestId("verification-counter")).toHaveTextContent("2 / 5");
    expect(screen.getByText("40%")).toBeInTheDocument();

    // Approve next sample -> drops by 1 to 1 / 5 (20%).
    fireEvent.click(screen.getByRole("button", { name: "Approve" }));
    expect(await screen.findByText("No samples left to review.")).toBeInTheDocument();
    expect(screen.getByTestId("verification-counter")).toHaveTextContent("1 / 5");
  });
});
