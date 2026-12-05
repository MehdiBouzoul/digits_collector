import { useCallback, useEffect, useRef, useState } from "react";

import { ActionButtons } from "./components/ActionButtons";
import { DigitDisplay } from "./components/DigitDisplay";
import { DrawingCanvas } from "./components/DrawingCanvas";
import { useDrawingCanvas } from "./hooks/useDrawingCanvas";
import { fetchNextDigit, submitSample } from "./services/api";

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
      await submitSample(digit, pngBlob);

      // Once the sample is saved, clear the canvas immediately and load the next digit.
      clearCanvas();

      const next = await fetchNextDigit();
      setDigit(next.digit);
    } catch {
      // Preserve current drawing on upload/export failure so the user can retry.
    } finally {
      isSubmittingRef.current = false;
      setIsSubmitting(false);
    }
  }, [clearCanvas, digit, exportPngBlob, hasDrawing]);

  return (
    <main className="flex min-h-dvh w-full flex-col items-center justify-center gap-6 bg-white px-4 py-6 text-black">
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
