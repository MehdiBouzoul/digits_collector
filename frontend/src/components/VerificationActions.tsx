interface VerificationActionsProps {
  disabled: boolean;
  isSubmitting: boolean;
  onReject: () => void;
  onApprove: () => void;
}

export function VerificationActions({
  disabled,
  isSubmitting,
  onReject,
  onApprove,
}: VerificationActionsProps) {
  const isDisabled = disabled || isSubmitting;

  return (
    <div className="grid w-full max-w-[420px] grid-cols-2 gap-4">
      <button
        type="button"
        onClick={onReject}
        disabled={isDisabled}
        aria-label="Reject"
        aria-busy={isSubmitting}
        className="flex h-12 items-center justify-center gap-2 border-2 border-red-500 bg-black text-base font-medium text-red-500 transition-colors hover:bg-red-500 hover:text-white disabled:cursor-not-allowed disabled:opacity-40 cursor-pointer"
      >
        <svg
          aria-hidden="true"
          viewBox="0 0 24 24"
          className="h-5 w-5"
          fill="none"
          stroke="currentColor"
          strokeWidth="2.5"
          strokeLinecap="square"
        >
          <path d="M6 6l12 12M18 6L6 18" />
        </svg>
        <span>Reject</span>
      </button>

      <button
        type="button"
        onClick={onApprove}
        disabled={isDisabled}
        aria-label="Approve"
        aria-busy={isSubmitting}
        className="flex h-12 items-center justify-center gap-2 border-2 border-green-500 bg-black text-base font-medium text-green-500 transition-colors hover:bg-green-500 hover:text-white disabled:cursor-not-allowed disabled:opacity-40 cursor-pointer"
      >
        <svg
          aria-hidden="true"
          viewBox="0 0 24 24"
          className="h-5 w-5"
          fill="none"
          stroke="currentColor"
          strokeWidth="2.5"
          strokeLinecap="square"
        >
          <path d="M5 13l4 4L19 7" />
        </svg>
        <span>Approve</span>
      </button>
    </div>
  );
}
