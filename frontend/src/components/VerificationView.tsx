import { useCallback, useEffect, useRef, useState } from "react";

import {
  AlreadyReviewedError,
  fetchNextVerificationSample,
  resolveApiUrl,
  submitVerificationDecision,
} from "../services/api";
import type { VerificationDecision, VerificationSample } from "../types";
import { getAnonymousReviewerId } from "../utils/reviewer";
import { DigitDisplay } from "./DigitDisplay";
import { SwipeSampleCard } from "./SwipeSampleCard";
import { VerificationActions } from "./VerificationActions";

export function VerificationView() {
  const [sample, setSample] = useState<VerificationSample | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [noticeMessage, setNoticeMessage] = useState<string | null>(null);

  const isSubmittingRef = useRef(false);
  const isMountedRef = useRef(true);
  const reviewerIdRef = useRef<string | null>(null);

  if (reviewerIdRef.current === null) {
    reviewerIdRef.current = getAnonymousReviewerId();
  }

  const loadNextSample = useCallback(async (signal?: AbortSignal) => {
    setIsLoading(true);
    setLoadError(false);

    try {
      const next = await fetchNextVerificationSample(signal);
      if (!isMountedRef.current) return;
      setSample(next);
    } catch (error: unknown) {
      if (error instanceof DOMException && error.name === "AbortError") {
        return;
      }
      if (!isMountedRef.current) return;
      setLoadError(true);
    } finally {
      if (isMountedRef.current) {
        setIsLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    isMountedRef.current = true;
    const controller = new AbortController();
    void loadNextSample(controller.signal);

    return () => {
      isMountedRef.current = false;
      controller.abort();
    };
  }, [loadNextSample]);

  const handleDecision = useCallback(
    async (decision: VerificationDecision) => {
      if (!sample || isSubmittingRef.current) {
        return;
      }

      isSubmittingRef.current = true;
      setIsSubmitting(true);
      setErrorMessage(null);
      setNoticeMessage(null);

      try {
        await submitVerificationDecision(
          sample.id,
          decision,
          reviewerIdRef.current ?? undefined
        );

        try {
          const next = await fetchNextVerificationSample();
          if (!isMountedRef.current) return;
          setSample(next);
          setLoadError(false);
        } catch {
          if (!isMountedRef.current) return;
          setSample(null);
          setLoadError(true);
        }
      } catch (error: unknown) {
        if (!isMountedRef.current) return;
        if (error instanceof AlreadyReviewedError) {
          setNoticeMessage("Sample was already reviewed. Loading another sample.");
          try {
            const next = await fetchNextVerificationSample();
            if (!isMountedRef.current) return;
            setSample(next);
            setLoadError(false);
          } catch {
            if (!isMountedRef.current) return;
            setSample(null);
            setLoadError(true);
          }
        } else {
          // Keep current sample on network/server failure so the reviewer can retry.
          setErrorMessage("Could not save decision. Please try again.");
        }
      } finally {
        isSubmittingRef.current = false;
        if (isMountedRef.current) {
          setIsSubmitting(false);
        }
      }
    },
    [sample]
  );

  if (isLoading && !sample) {
    return (
      <div
        data-testid="verification-initial-loading"
        className="flex flex-col items-center justify-center gap-4 py-12"
      >
        <div className="h-8 w-8 animate-spin rounded-full border-2 border-neutral-700 border-t-white" />
      </div>
    );
  }

  if (loadError && !sample) {
    return (
      <div className="flex flex-col items-center justify-center gap-4 py-12 text-center">
        <p className="text-sm text-neutral-300">Unable to load pending sample.</p>
        <button
          type="button"
          onClick={() => void loadNextSample()}
          className="h-10 border-2 border-white bg-black px-5 text-sm font-medium text-white hover:bg-white hover:text-black transition-colors cursor-pointer"
        >
          Retry
        </button>
      </div>
    );
  }

  if (!sample) {
    return (
      <div className="flex flex-col items-center justify-center py-12 text-center">
        <p className="text-base font-medium text-neutral-300">No samples left to review.</p>
      </div>
    );
  }

  return (
    <>
      <DigitDisplay digit={sample.label} />
      <SwipeSampleCard
        sampleId={sample.id}
        label={sample.label}
        imageUrl={resolveApiUrl(sample.image_url)}
        disabled={isSubmitting}
        isSubmitting={isSubmitting}
        onDecision={handleDecision}
      />
      <VerificationActions
        disabled={!sample}
        isSubmitting={isSubmitting}
        onReject={() => void handleDecision("rejected")}
        onApprove={() => void handleDecision("approved")}
      />
      {errorMessage && (
        <p role="alert" className="text-center text-xs font-medium text-red-400">
          {errorMessage}
        </p>
      )}
      {noticeMessage && !errorMessage && (
        <p role="status" className="text-center text-xs text-neutral-400">
          {noticeMessage}
        </p>
      )}
    </>
  );
}
