import { useCallback, useEffect, useRef, useState } from "react";

import { ActionButtons } from "./components/ActionButtons";
import { DigitDisplay } from "./components/DigitDisplay";
import { DrawingCanvas } from "./components/DrawingCanvas";
import { useDrawingCanvas } from "./hooks/useDrawingCanvas";
import { fetchNextDigit, submitSample } from "./services/api";

function randomFallbackDigit(): number {
  return Math.floor(Math.random() * 10);
}

export function App() {
  const [digit, setDigit] = useState<number | null>(null);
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
    </main>
  );
}

export default App;
