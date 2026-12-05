import type { PointerEventHandler, RefObject } from "react";

export type CanvasFrameStatus = "idle" | "submitting" | "success";

interface DrawingCanvasProps {
  canvasRef: RefObject<HTMLCanvasElement | null>;
  status?: CanvasFrameStatus;
  pointerHandlers: {
    onPointerDown: PointerEventHandler<HTMLCanvasElement>;
    onPointerMove: PointerEventHandler<HTMLCanvasElement>;
    onPointerUp: PointerEventHandler<HTMLCanvasElement>;
    onPointerCancel: PointerEventHandler<HTMLCanvasElement>;
  };
}

export function DrawingCanvas({
  canvasRef,
  status = "idle",
  pointerHandlers,
}: DrawingCanvasProps) {
  const isSubmitting = status === "submitting";
  const isSuccess = status === "success";

  return (
    <div
      data-testid="canvas-frame"
      data-status={status}
      className={`relative w-full max-w-[420px] aspect-square overflow-hidden p-[3px] transition-shadow duration-200 ${
        isSubmitting
          ? "bg-neutral-800 shadow-[0_0_24px_rgba(255,255,255,0.2)]"
          : isSuccess
            ? "bg-white animate-border-confirm"
            : "bg-white"
      }`}
    >
      {isSubmitting && (
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-[-50%] animate-border-sweep"
          style={{
            background:
              "conic-gradient(from 0deg, transparent 0deg 220deg, #525252 265deg, #ffffff 320deg, #525252 350deg, transparent 360deg)",
          }}
        />
      )}

      <div className="relative h-full w-full bg-white">
        <canvas
          ref={canvasRef}
          data-testid="drawing-canvas"
          aria-label="Drawing canvas"
          className="block h-full w-full touch-none select-none cursor-crosshair bg-white"
          {...pointerHandlers}
        />
      </div>
    </div>
  );
}
