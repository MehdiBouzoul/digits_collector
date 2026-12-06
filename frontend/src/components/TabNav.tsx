export type AppTab = "collection" | "verification";

interface TabNavProps {
  activeTab: AppTab;
  onSelectTab: (tab: AppTab) => void;
}

export function TabNav({ activeTab, onSelectTab }: TabNavProps) {
  return (
    <header className="flex w-full justify-center pt-4 pb-1 px-4">
      <nav
        aria-label="Primary navigation"
        role="tablist"
        className="inline-flex border border-neutral-700 bg-black"
      >
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === "collection"}
          onClick={() => onSelectTab("collection")}
          className={`px-4 py-1.5 text-xs font-medium tracking-wide transition-colors cursor-pointer ${
            activeTab === "collection"
              ? "bg-white text-black"
              : "bg-black text-neutral-400 hover:text-white"
          }`}
        >
          Collection
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === "verification"}
          onClick={() => onSelectTab("verification")}
          className={`border-l border-neutral-700 px-4 py-1.5 text-xs font-medium tracking-wide transition-colors cursor-pointer ${
            activeTab === "verification"
              ? "bg-white text-black"
              : "bg-black text-neutral-400 hover:text-white"
          }`}
        >
          Data Verification
        </button>
      </nav>
    </header>
  );
}
