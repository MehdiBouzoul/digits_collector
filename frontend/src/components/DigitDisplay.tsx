interface DigitDisplayProps {
  digit: number | null;
}

export function DigitDisplay({ digit }: DigitDisplayProps) {
  return (
    <div
      aria-live="polite"
      data-testid="assigned-digit"
      className="flex h-24 w-full items-center justify-center select-none sm:h-28"
    >
      <span className="text-7xl leading-none font-bold tracking-tight text-white sm:text-8xl">
        {digit !== null ? digit : ""}
      </span>
    </div>
  );
}
