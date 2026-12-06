import { useCallback, useEffect, useRef, useState } from "react";
import type { PointerEvent as ReactPointerEvent } from "react";

import type { VerificationDecision } from "../types";

interface SwipeSampleCardProps {
  sampleId: string;
  label: number;
  imageUrl: string;
  disabled: boolean;
  isSubmitting: boolean;
  onDecision: (decision: VerificationDecision) => void;
}

function getSwipeThreshold(element: HTMLDivElement | null): number {
  const width = element?.getBoundingClientRect().width ?? 0;
  if (width <= 0) {
    return 90;
  }
  return Math.min(110, Math.max(70, width * 0.28));
}

export function SwipeSampleCard({
  sampleId,
  label,
  imageUrl,
  disabled,
  isSubmitting,
  onDecision,
}: SwipeSampleCardProps) {
  const cardRef = useRef<HTMLDivElement | null>(null);
  const activePointerIdRef = useRef<number | null>(null);
  const startPointRef = useRef<{ x: number; y: number } | null>(null);
  const currentDxRef = useRef(0);

  const [dragOffset, setDragOffset] = useState<{ x: number; y: number }>({ x: 0, y: 0 });
  const [isDragging, setIsDragging] = useState(false);
  const [imageFailed, setImageFailed] = useState(false);

  // Reset drag position and image error state whenever a new sample is loaded.
  useEffect(() => {
    activePointerIdRef.current = null;
    startPointRef.current = null;
    currentDxRef.current = 0;
    setIsDragging(false);
    setDragOffset({ x: 0, y: 0 });
    setImageFailed(false);
  }, [sampleId]);

  const threshold = getSwipeThreshold(cardRef.current);
  const absX = Math.abs(dragOffset.x);
  const progress = Math.min(1, absX / threshold);
  const direction: "approve" | "reject" | null =
    dragOffset.x > 6 ? "approve" : dragOffset.x < -6 ? "reject" : null;

  const handlePointerDown = useCallback(
    (event: ReactPointerEvent<HTMLDivElement>) => {
      if (disabled || isSubmitting) return;
      if (event.pointerType === "mouse" && event.button !== 0) return;
      if (activePointerIdRef.current !== null) return;

      const pointerId = event.pointerId ?? 0;
      activePointerIdRef.current = pointerId;
      startPointRef.current = { x: event.clientX, y: event.clientY };
      currentDxRef.current = 0;
      setIsDragging(true);

      try {
        event.currentTarget.setPointerCapture(pointerId);
      } catch {
        // Ignore if pointer capture is unavailable in synthetic/test environments.
      }
    },
    [disabled, isSubmitting]
  );

  const handlePointerMove = useCallback(
    (event: ReactPointerEvent<HTMLDivElement>) => {
      const pointerId = event.pointerId ?? 0;
      if (activePointerIdRef.current !== pointerId || !startPointRef.current) return;

      const dx = event.clientX - startPointRef.current.x;
      const dy = event.clientY - startPointRef.current.y;
      currentDxRef.current = dx;
      setDragOffset({ x: dx, y: dy * 0.12 });
    },
    []
  );

  const finishDrag = useCallback(
    (event: ReactPointerEvent<HTMLDivElement>, cancelled: boolean) => {
      const pointerId = event.pointerId ?? 0;
      if (activePointerIdRef.current !== pointerId) return;

      try {
        if (event.currentTarget.hasPointerCapture?.(pointerId)) {
          event.currentTarget.releasePointerCapture(pointerId);
        }
      } catch {
        // Ignore release errors when pointer has already ended.
      }

      const startPoint = startPointRef.current;
      const usesSyntheticZeroCoords =
        event.clientX === 0 && event.clientY === 0 && currentDxRef.current !== 0;
      const finalDx = usesSyntheticZeroCoords
        ? currentDxRef.current
        : startPoint
          ? event.clientX - startPoint.x
          : currentDxRef.current;
      const activeThreshold = getSwipeThreshold(cardRef.current);

      activePointerIdRef.current = null;
      startPointRef.current = null;
      currentDxRef.current = 0;
      setIsDragging(false);
      setDragOffset({ x: 0, y: 0 });

      if (cancelled || disabled || isSubmitting) {
        return;
      }

      if (finalDx >= activeThreshold) {
        onDecision("approved");
      } else if (finalDx <= -activeThreshold) {
        onDecision("rejected");
      }
    },
    [disabled, isSubmitting, onDecision]
  );

  const rotationDeg = Math.max(-12, Math.min(12, dragOffset.x * 0.04));
  const borderClass =
    direction === "approve"
      ? "border-green-500"
      : direction === "reject"
        ? "border-red-500"
        : isSubmitting
          ? "border-neutral-600"
          : "border-white";

  return (
    <div className="relative flex w-full max-w-[420px] flex-col items-center gap-3">
      <div
        ref={cardRef}
        data-testid="verification-card"
        data-swipe-direction={direction ?? "none"}
        onPointerDown={handlePointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={(event) => finishDrag(event, false)}
        onPointerCancel={(event) => finishDrag(event, true)}
        style={{
          transform: `translate3d(${dragOffset.x}px, ${dragOffset.y}px, 0) rotate(${rotationDeg}deg)`,
          transition: isDragging ? "none" : "transform 220ms cubic-bezier(0.22, 1, 0.36, 1)",
        }}
        className={`relative aspect-square w-full overflow-hidden border-[3px] bg-white touch-none select-none ${
          disabled || isSubmitting ? "cursor-default" : "cursor-grab active:cursor-grabbing"
        } ${borderClass}`}
      >
        {imageFailed ? (
          <div className="flex h-full w-full items-center justify-center bg-white px-4 text-center text-sm text-neutral-600">
            Unable to display image
          </div>
        ) : (
          <img
            src={imageUrl}
            alt={`Handwritten digit ${label}`}
            draggable={false}
            onError={() => setImageFailed(true)}
            className="pointer-events-none block h-full w-full object-contain select-none"
          />
        )}

        {direction === "approve" && (
          <div
            aria-hidden="true"
            style={{ opacity: Math.max(0.15, progress) }}
            className="pointer-events-none absolute inset-0 flex items-start justify-start bg-green-500/10 p-4"
          >
            <span className="border-2 border-green-600 bg-white/95 px-3 py-1 text-sm font-bold tracking-wider text-green-600">
              APPROVE
            </span>
          </div>
        )}

        {direction === "reject" && (
          <div
            aria-hidden="true"
            style={{ opacity: Math.max(0.15, progress) }}
            className="pointer-events-none absolute inset-0 flex items-start justify-end bg-red-500/10 p-4"
          >
            <span className="border-2 border-red-600 bg-white/95 px-3 py-1 text-sm font-bold tracking-wider text-red-600">
              REJECT
            </span>
          </div>
        )}

        {isSubmitting && (
          <div
            data-testid="verification-loading"
            className="pointer-events-none absolute inset-0 flex items-center justify-center bg-black/25"
          >
            <span className="border border-white bg-black px-3 py-1 text-xs font-medium tracking-wide text-white">
              Saving...
            </span>
          </div>
        )}
      </div>

      <div className="flex w-full items-center justify-between px-1 text-xs font-medium tracking-wider uppercase select-none">
        <span
          className={`transition-opacity ${
            direction === "reject" ? "text-red-500 opacity-100" : "text-red-500/80"
          }`}
        >
          ← Reject
        </span>
        <span
          className={`transition-opacity ${
            direction === "approve" ? "text-green-500 opacity-100" : "text-green-500/80"
          }`}
        >
          Approve →
        </span>
      </div>
    </div>
  );
}
