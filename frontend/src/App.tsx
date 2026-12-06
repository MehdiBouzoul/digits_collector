import { useState } from "react";

import { CollectionView } from "./components/CollectionView";
import { TabNav, type AppTab } from "./components/TabNav";
import { VerificationView } from "./components/VerificationView";

export function App() {
  const [activeTab, setActiveTab] = useState<AppTab>("collection");

  return (
    <div className="flex min-h-dvh w-full flex-col bg-black text-white">
      <TabNav activeTab={activeTab} onSelectTab={setActiveTab} />
      <main className="flex flex-1 w-full flex-col items-center justify-center gap-6 px-4 py-4">
        {activeTab === "collection" ? <CollectionView /> : <VerificationView />}
      </main>
    </div>
  );
}

export default App;
