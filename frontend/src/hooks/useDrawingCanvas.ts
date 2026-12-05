import { useCallback, useEffect, useRef, useState } from "react";
import type { PointerEvent as ReactPointerEvent } from "react";

interface Point {
  x: number;
  y: number;
}

const STROKE_WIDTH_CSS_PX = 16;

function clamp(value: number, min: number, max: number): number {
  return Math.min(Math.max(value, min), max);
}

function getRelativePoint(canvas: HTMLCanvasElement, clientX: number, clientY: number): Point {
  const rect = canvas.getBoundingClientRect();
  return {
    x: clamp(clientX - rect.left, 0, rect.width),
    y: clamp(clientY - rect.top, 0, rect.height),
  };
}

function fillWhiteBackground(canvas: HTMLCanvasElement, ctx: CanvasRenderingContext2D): void {
  ctx.save();
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  ctx.fillStyle = "#FFFFFF";
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.restore();
}

export function useDrawingCanvas(disabled = false) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const activePointerIdRef = useRef<number | null>(null);
  const lastPointRef = useRef<Point | null>(null);
  const hasDrawingRef = useRef(false);
  const cssSizeRef = useRef<{ width: number; height: number }>({ width: 0, height: 0 });

  const [hasDrawing, setHasDrawing] = useState(false);

  const configureContext = useCallback((ctx: CanvasRenderingContext2D, dpr: number) => {
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.strokeStyle = "#000000";
    ctx.fillStyle = "#000000";
    ctx.lineWidth = STROKE_WIDTH_CSS_PX;
    ctx.lineCap = "round";
    ctx.lineJoin = "round";
  }, []);

  const syncCanvasDimensions = useCallback(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    const rect = canvas.getBoundingClientRect();
    const cssWidth = Math.round(rect.width);
    const cssHeight = Math.round(rect.height);
    if (cssWidth <= 0 || cssHeight <= 0) return;

    const dpr = Math.max(window.devicePixelRatio || 1, 1);
    const targetWidth = Math.max(1, Math.round(cssWidth * dpr));
    const targetHeight = Math.max(1, Math.round(cssHeight * dpr));

    if (canvas.width === targetWidth && canvas.height === targetHeight) {
      cssSizeRef.current = { width: cssWidth, height: cssHeight };
      return;
    }

    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    let snapshot: HTMLCanvasElement | null = null;
    if (hasDrawingRef.current && canvas.width > 0 && canvas.height > 0) {
      snapshot = document.createElement("canvas");
      snapshot.width = canvas.width;
      snapshot.height = canvas.height;
      const snapshotCtx = snapshot.getContext("2d");
      if (snapshotCtx) {
        snapshotCtx.drawImage(canvas, 0, 0);
      } else {
        snapshot = null;
      }
    }

    canvas.width = targetWidth;
    canvas.height = targetHeight;
    cssSizeRef.current = { width: cssWidth, height: cssHeight };

    fillWhiteBackground(canvas, ctx);
    configureContext(ctx, dpr);

    if (snapshot) {
      ctx.drawImage(snapshot, 0, 0, cssWidth, cssHeight);
    }
  }, [configureContext]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    syncCanvasDimensions();

    let resizeObserver: ResizeObserver | null = null;
    if (typeof ResizeObserver !== "undefined") {
      resizeObserver = new ResizeObserver(() => {
        syncCanvasDimensions();
      });
      resizeObserver.observe(canvas);
    }

    const handleWindowResize = () => syncCanvasDimensions();
    window.addEventListener("resize", handleWindowResize);

    return () => {
      resizeObserver?.disconnect();
      window.removeEventListener("resize", handleWindowResize);
    };
  }, [syncCanvasDimensions]);

  const drawDot = useCallback((ctx: CanvasRenderingContext2D, point: Point) => {
    ctx.beginPath();
    ctx.arc(point.x, point.y, STROKE_WIDTH_CSS_PX / 2, 0, Math.PI * 2);
    ctx.fillStyle = "#000000";
    ctx.fill();
  }, []);

  const drawSegment = useCallback((ctx: CanvasRenderingContext2D, from: Point, to: Point) => {
    ctx.beginPath();
    ctx.moveTo(from.x, from.y);
    ctx.lineTo(to.x, to.y);
    ctx.strokeStyle = "#000000";
    ctx.lineWidth = STROKE_WIDTH_CSS_PX;
    ctx.lineCap = "round";
    ctx.lineJoin = "round";
    ctx.stroke();
  }, []);

  const handlePointerDown = useCallback(
    (event: ReactPointerEvent<HTMLCanvasElement>) => {
      if (disabled) return;
      if (event.pointerType === "mouse" && event.button !== 0) return;
      if (activePointerIdRef.current !== null) return;

      const canvas = canvasRef.current;
      if (!canvas) return;
      const ctx = canvas.getContext("2d");
      if (!ctx) return;

      event.preventDefault();
      try {
        canvas.setPointerCapture(event.pointerId);
      } catch {
        // Ignore if pointer capture is unsupported in a synthetic/test environment.
      }

      const dpr = Math.max(window.devicePixelRatio || 1, 1);
      configureContext(ctx, dpr);

      const point = getRelativePoint(canvas, event.clientX, event.clientY);
      activePointerIdRef.current = event.pointerId;
      lastPointRef.current = point;

      drawDot(ctx, point);
      hasDrawingRef.current = true;
      setHasDrawing(true);
    },
    [configureContext, disabled, drawDot]
  );

  const handlePointerMove = useCallback(
    (event: ReactPointerEvent<HTMLCanvasElement>) => {
      if (disabled) return;
      if (activePointerIdRef.current !== event.pointerId) return;

      const canvas = canvasRef.current;
      if (!canvas) return;
      const ctx = canvas.getContext("2d");
      if (!ctx) return;

      event.preventDefault();

      const nativeEvent = event.nativeEvent as PointerEvent;
      const events =
        typeof nativeEvent.getCoalescedEvents === "function"
          ? nativeEvent.getCoalescedEvents()
          : [nativeEvent];
      const sourceEvents = events.length > 0 ? events : [nativeEvent];

      for (const item of sourceEvents) {
        const nextPoint = getRelativePoint(canvas, item.clientX, item.clientY);
        const prevPoint = lastPointRef.current ?? nextPoint;
        drawSegment(ctx, prevPoint, nextPoint);
        lastPointRef.current = nextPoint;
      }

      hasDrawingRef.current = true;
      setHasDrawing(true);
    },
    [disabled, drawSegment]
  );

  const endStroke = useCallback((event: ReactPointerEvent<HTMLCanvasElement>) => {
    if (activePointerIdRef.current !== event.pointerId) return;

    const canvas = canvasRef.current;
    if (canvas) {
      try {
        if (canvas.hasPointerCapture?.(event.pointerId)) {
          canvas.releasePointerCapture(event.pointerId);
        }
      } catch {
        // Ignore release errors when pointer already ended.
      }
    }

    activePointerIdRef.current = null;
    lastPointRef.current = null;
  }, []);

  const clearCanvas = useCallback(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    const ctx = canvas.getContext("2d");
    if (ctx) {
      fillWhiteBackground(canvas, ctx);
    }

    activePointerIdRef.current = null;
    lastPointRef.current = null;
    hasDrawingRef.current = false;
    setHasDrawing(false);
  }, []);

  const exportPngBlob = useCallback((): Promise<Blob> => {
    return new Promise((resolve, reject) => {
      const canvas = canvasRef.current;
      if (!canvas || !hasDrawingRef.current) {
        reject(new Error("Canvas is empty"));
        return;
      }

      canvas.toBlob((blob) => {
        if (!blob) {
          reject(new Error("Failed to export canvas as PNG"));
          return;
        }
        resolve(blob);
      }, "image/png");
    });
  }, []);

  return {
    canvasRef,
    hasDrawing,
    clearCanvas,
    exportPngBlob,
    pointerHandlers: {
      onPointerDown: handlePointerDown,
      onPointerMove: handlePointerMove,
      onPointerUp: endStroke,
      onPointerCancel: endStroke,
    },
  };
}
