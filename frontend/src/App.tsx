import { useCallback, useEffect, useRef, useState } from "react";

import { ActionButtons } from "./components/ActionButtons";
import { CommunityProgress } from "./components/CommunityProgress";
import { DigitDisplay } from "./components/DigitDisplay";
import { DrawingCanvas, type CanvasFrameStatus } from "./components/DrawingCanvas";
import { useDrawingCanvas } from "./hooks/useDrawingCanvas";
import { fetchCommunityStats, fetchNextDigit, submitSample } from "./services/api";
import type { CommunityStatsResponse } from "./types";
import { playSubmitSound, prepareSubmitSound } from "./utils/sound";

function randomFallbackDigit(): number {
  return Math.floor(Math.random() * 10);
}

export function App() {
  const [digit, setDigit] = useState<number | null>(null);
  const [stats, setStats] = useState<CommunityStatsResponse | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [showSuccessPulse, setShowSuccessPulse] = useState(false);
  const isSubmittingRef = useRef(false);
  const pulseTimerRef = useRef<number | null>(null);

  const { canvasRef, hasDrawing, clearCanvas, exportPngBlob, pointerHandlers } =
    useDrawingCanvas(isSubmitting);

  useEffect(() => {
    const controller = new AbortController();

    fetchNextDigit(controller.signal)
      .then((data) => {
        setDigit(data.digit);
      })
      .catch((error: unknown) => {
        if (error instanceof DOMException && error.name === "AbortError") {
          return;
        }
        setDigit((current) => current ?? randomFallbackDigit());
      });

    fetchCommunityStats(controller.signal)
      .then((data) => {
        setStats(data);
      })
      .catch(() => {
        // Keep stats hidden when the stats endpoint is unreachable.
      });

    return () => {
      controller.abort();
      if (pulseTimerRef.current !== null) {
        window.clearTimeout(pulseTimerRef.current);
      }
    };
  }, []);

  const handleValidate = useCallback(async () => {
    if (digit === null || !hasDrawing || isSubmittingRef.current) {
      return;
    }

    prepareSubmitSound();
    isSubmittingRef.current = true;
    setIsSubmitting(true);
    setShowSuccessPulse(false);

    try {
      const pngBlob = await exportPngBlob();
      const created = await submitSample(digit, pngBlob);

      playSubmitSound();
      setShowSuccessPulse(true);
      if (pulseTimerRef.current !== null) {
        window.clearTimeout(pulseTimerRef.current);
      }
      pulseTimerRef.current = window.setTimeout(() => {
        setShowSuccessPulse(false);
      }, 280);

      // Once the sample is saved, clear the canvas immediately and display the next digit
      // returned in the same response (avoiding a second sequential network round-trip).
      clearCanvas();

      setStats((prev) =>
        prev
          ? {
              total_samples: prev.total_samples + 1,
              today_samples: prev.today_samples + 1,
            }
          : { total_samples: 1, today_samples: 1 }
      );
      void fetchCommunityStats()
        .then((latest) => setStats(latest))
        .catch(() => {});

      if (
        typeof created.next_digit === "number" &&
        Number.isInteger(created.next_digit) &&
        created.next_digit >= 0 &&
        created.next_digit <= 9
      ) {
        setDigit(created.next_digit);
      } else {
        try {
          const next = await fetchNextDigit();
          setDigit(next.digit);
        } catch {
          setDigit(randomFallbackDigit());
        }
      }
    } catch {
      // Preserve current drawing on upload/export failure so the user can retry.
    } finally {
      isSubmittingRef.current = false;
      setIsSubmitting(false);
    }
  }, [clearCanvas, digit, exportPngBlob, hasDrawing]);

  const frameStatus: CanvasFrameStatus = isSubmitting
    ? "submitting"
    : showSuccessPulse
      ? "success"
      : "idle";

  return (
    <main className="flex min-h-dvh w-full flex-col items-center justify-center gap-6 bg-black px-4 py-6 text-white">
      <DigitDisplay digit={digit} />
      <DrawingCanvas
        canvasRef={canvasRef}
        status={frameStatus}
        pointerHandlers={pointerHandlers}
      />
      <ActionButtons
        canValidate={digit !== null && hasDrawing}
        isSubmitting={isSubmitting}
        onErase={clearCanvas}
        onValidate={handleValidate}
      />
      <CommunityProgress stats={stats} />
    </main>
  );
}

export default App;
