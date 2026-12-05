interface ActionButtonsProps {
  canValidate: boolean;
  isSubmitting: boolean;
  onErase: () => void;
  onValidate: () => void;
}

export function ActionButtons({
  canValidate,
  isSubmitting,
  onErase,
  onValidate,
}: ActionButtonsProps) {
  return (
    <div className="grid w-full max-w-[420px] grid-cols-2 gap-4">
      <button
        type="button"
        onClick={onErase}
        disabled={isSubmitting}
        className="h-12 border-2 border-white bg-black text-base font-medium text-white transition-opacity disabled:cursor-not-allowed disabled:opacity-40 cursor-pointer"
      >
        Erase
      </button>
      <button
        type="button"
        onClick={onValidate}
        disabled={!canValidate || isSubmitting}
        aria-busy={isSubmitting}
        className="h-12 border-2 border-white bg-white text-base font-medium text-black transition-opacity disabled:cursor-not-allowed disabled:opacity-40 cursor-pointer"
      >
        {isSubmitting ? "Saving..." : "Validate"}
      </button>
    </div>
  );
}
