import { useCallback, useEffect, useRef, useState } from "react";

import { ActionButtons } from "./components/ActionButtons";
import { CommunityProgress } from "./components/CommunityProgress";
import { DigitDisplay } from "./components/DigitDisplay";
import { DrawingCanvas } from "./components/DrawingCanvas";
import { useDrawingCanvas } from "./hooks/useDrawingCanvas";
import { fetchCommunityStats, fetchNextDigit, submitSample } from "./services/api";
import type { CommunityStatsResponse } from "./types";

function randomFallbackDigit(): number {
  return Math.floor(Math.random() * 10);
}

export function App() {
  const [digit, setDigit] = useState<number | null>(null);
  const [stats, setStats] = useState<CommunityStatsResponse | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const isSubmittingRef = useRef(false);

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
    };
  }, []);

  const handleValidate = useCallback(async () => {
    if (digit === null || !hasDrawing || isSubmittingRef.current) {
      return;
    }

    isSubmittingRef.current = true;
    setIsSubmitting(true);

    try {
      const pngBlob = await exportPngBlob();
      const created = await submitSample(digit, pngBlob);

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

  return (
    <main className="flex min-h-dvh w-full flex-col items-center justify-center gap-6 bg-black px-4 py-6 text-white">
      <DigitDisplay digit={digit} />
      <DrawingCanvas canvasRef={canvasRef} pointerHandlers={pointerHandlers} />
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
