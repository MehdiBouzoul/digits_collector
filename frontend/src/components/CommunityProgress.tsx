import type { CommunityStatsResponse } from "../types";

const MILESTONES = [1000, 2000, 5000];

export function getNextMilestone(totalSamples: number): number {
  const next = MILESTONES.find((milestone) => totalSamples < milestone);
  if (next !== undefined) {
    return next;
  }
  return Math.ceil((totalSamples + 1) / 5000) * 5000;
}

interface CommunityProgressProps {
  stats: CommunityStatsResponse | null;
}

export function CommunityProgress({ stats }: CommunityProgressProps) {
  if (!stats) {
    return null;
  }

  const milestone = getNextMilestone(stats.total_samples);
  const ratio = Math.min(1, Math.max(0, stats.total_samples / milestone));
  const percent = Math.round(ratio * 100);

  const radius = 22;
  const circumference = 2 * Math.PI * radius;
  const strokeDashoffset = circumference * (1 - ratio);

  const impactMessage =
    stats.today_samples > 0
      ? `Your contributions helped us collect ${stats.today_samples.toLocaleString()} more handwriting ${
          stats.today_samples === 1 ? "sample" : "samples"
        } today!`
      : "Be the first to contribute a handwriting sample today!";

  return (
    <section
      aria-label="Community collection progress"
      className="flex w-full max-w-[420px] flex-col items-center gap-3 pt-1"
    >
      <div className="flex items-center gap-3">
        <div className="relative h-14 w-14 shrink-0">
          <svg
            viewBox="0 0 56 56"
            className="h-full w-full -rotate-90"
            role="progressbar"
            aria-valuenow={stats.total_samples}
            aria-valuemin={0}
            aria-valuemax={milestone}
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
          <span className="text-sm font-medium text-white">
            {stats.total_samples.toLocaleString()} / {milestone.toLocaleString()}
          </span>
          <span className="text-xs text-neutral-400">
            Next milestone: {milestone.toLocaleString()} samples
          </span>
        </div>
      </div>

      <p className="text-center text-xs text-neutral-300">{impactMessage}</p>
    </section>
  );
}
