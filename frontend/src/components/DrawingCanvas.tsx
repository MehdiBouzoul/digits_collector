import type { PointerEventHandler, RefObject } from "react";

interface DrawingCanvasProps {
  canvasRef: RefObject<HTMLCanvasElement | null>;
  pointerHandlers: {
    onPointerDown: PointerEventHandler<HTMLCanvasElement>;
    onPointerMove: PointerEventHandler<HTMLCanvasElement>;
    onPointerUp: PointerEventHandler<HTMLCanvasElement>;
    onPointerCancel: PointerEventHandler<HTMLCanvasElement>;
  };
}

export function DrawingCanvas({ canvasRef, pointerHandlers }: DrawingCanvasProps) {
  return (
    <div className="w-full max-w-[420px] aspect-square border-2 border-black bg-white">
      <canvas
        ref={canvasRef}
        data-testid="drawing-canvas"
        aria-label="Drawing canvas"
        className="block h-full w-full touch-none select-none cursor-crosshair bg-white"
        {...pointerHandlers}
      />
    </div>
  );
}
