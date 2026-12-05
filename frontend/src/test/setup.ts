import "@testing-library/jest-dom/vitest";

class MockResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}

if (typeof window !== "undefined") {
  window.ResizeObserver = MockResizeObserver as unknown as typeof ResizeObserver;
}

if (typeof HTMLCanvasElement !== "undefined") {
  HTMLCanvasElement.prototype.getBoundingClientRect = function () {
    return {
      width: 300,
      height: 300,
      top: 0,
      left: 0,
      bottom: 300,
      right: 300,
      x: 0,
      y: 0,
      toJSON: () => ({}),
    };
  };

  HTMLCanvasElement.prototype.getContext = (() =>
    ({
      fillStyle: "#FFFFFF",
      strokeStyle: "#000000",
      lineWidth: 16,
      lineCap: "round",
      lineJoin: "round",
      save: () => {},
      restore: () => {},
      setTransform: () => {},
      fillRect: () => {},
      drawImage: () => {},
      beginPath: () => {},
      arc: () => {},
      fill: () => {},
      moveTo: () => {},
      lineTo: () => {},
      stroke: () => {},
    }) as unknown as CanvasRenderingContext2D) as unknown as typeof HTMLCanvasElement.prototype.getContext;

  HTMLCanvasElement.prototype.toBlob = function (callback: BlobCallback, type?: string) {
    callback(new Blob(["mock-png"], { type: type ?? "image/png" }));
  };
}
