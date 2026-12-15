import { ConversationRail } from "./components/ConversationRail";
import { Header } from "./components/Header";
import { Toasts } from "./components/Toast";
import { TooltipProvider } from "./components/motion/tooltip";
import { WorkspaceRail } from "./components/WorkspaceRail";
import { SoundProvider } from "./lib/sound";

export default function App() {
  return (
    // beUI components can play UI sounds; Rezno keeps them off.
    <SoundProvider enabled={false}>
      <TooltipProvider>
        <div className="min-h-screen w-full bg-[var(--background)] text-[var(--foreground)] antialiased min-[900px]:h-screen min-[900px]:overflow-hidden">
          <a
            href="#workspace"
            className="sr-only focus-visible:not-sr-only focus-visible:fixed focus-visible:left-3 focus-visible:top-3 focus-visible:z-50 focus-visible:rounded-[var(--radius-md)] focus-visible:border focus-visible:border-[var(--border)] focus-visible:bg-[var(--card)] focus-visible:px-3 focus-visible:py-2 focus-visible:text-sm focus-visible:ring-[3px] focus-visible:ring-[var(--ring)]"
          >
            Skip to workspace
          </a>
          <main className="mx-auto flex w-full max-w-[1680px] flex-col px-4 pb-6 pt-[10px] min-[900px]:h-full min-[900px]:overflow-hidden min-[900px]:px-[26px] min-[900px]:pb-5">
            <Header />
            <div className="flex w-full flex-col gap-6 pt-4 min-[900px]:min-h-0 min-[900px]:flex-1 min-[900px]:flex-row min-[900px]:gap-8 min-[900px]:overflow-hidden">
              <ConversationRail />
              <WorkspaceRail />
            </div>
          </main>
          <Toasts />
        </div>
      </TooltipProvider>
    </SoundProvider>
  );
}
