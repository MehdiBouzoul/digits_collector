import type { VerificationStatsResponse } from "../types";

interface VerificationProgressProps {
  stats: VerificationStatsResponse | null;
}

export function VerificationProgress({ stats }: VerificationProgressProps) {
  if (!stats) {
    return null;
  }

  const ratio =
    stats.total_samples > 0
      ? Math.min(1, Math.max(0, stats.pending_samples / stats.total_samples))
      : 0;
  const percent = Math.round(ratio * 100);

  const radius = 22;
  const circumference = 2 * Math.PI * radius;
  const strokeDashoffset = circumference * (1 - ratio);

  return (
    <section
      aria-label="Verification queue progress"
      className="flex w-full max-w-[420px] flex-col items-center gap-3 pt-1"
    >
      <div className="flex items-center gap-3">
        <div className="relative h-14 w-14 shrink-0">
          <svg
            viewBox="0 0 56 56"
            className="h-full w-full -rotate-90"
            role="progressbar"
            aria-label="Remaining unverified samples"
            aria-valuenow={stats.pending_samples}
            aria-valuemin={0}
            aria-valuemax={stats.total_samples}
          >
            <circle
              cx="28"
              cy="28"
              r={radius}
              fill="none"
              stroke="#262626"
              strokeWidth="4"
            />
            <circle
              cx="28"
              cy="28"
              r={radius}
              fill="none"
              stroke="#FFFFFF"
              strokeWidth="4"
              strokeLinecap="round"
              strokeDasharray={circumference}
              strokeDashoffset={strokeDashoffset}
            />
          </svg>
          <span className="absolute inset-0 flex items-center justify-center text-xs font-medium text-white">
            {percent}%
          </span>
        </div>

        <div className="flex flex-col text-left">
          <span data-testid="verification-counter" className="text-sm font-medium text-white">
            {stats.pending_samples.toLocaleString()} / {stats.total_samples.toLocaleString()}
          </span>
          <span className="text-xs text-neutral-400">Goal: 0 unverified</span>
        </div>
      </div>
    </section>
  );
}
