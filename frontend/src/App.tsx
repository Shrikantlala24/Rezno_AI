import { Drawer } from "@/components/motion/drawer";
import { ConversationRail } from "./components/ConversationRail";
import { Header } from "./components/Header";
import { Toasts } from "./components/Toast";
import { TooltipProvider } from "./components/motion/tooltip";
import { WorkspaceRail } from "./components/WorkspaceRail";
import { SoundProvider } from "./lib/sound";
import { useMedia } from "./lib/use-media";
import { selectCurrentRun, useApp } from "./store";
import { PanelRightOpen } from "lucide-react";

/** On a phone the workspace opens as a drawer from this button, so the chat keeps the whole screen. */
function WorkspaceDrawer() {
  const open = useApp((s) => s.workspaceOpen);
  const setOpen = useApp((s) => s.setWorkspaceOpen);
  const run = useApp(selectCurrentRun);
  return (
    <>
      {run && (
        <button
          type="button"
          onClick={() => setOpen(true)}
          className="fixed bottom-40 right-4 z-30 flex h-10 items-center gap-2 rounded-full border border-[var(--border)] bg-[var(--card)] px-4 text-sm text-[var(--foreground)] shadow-[var(--shadow-float)] focus-visible:outline-hidden focus-visible:ring-[3px] focus-visible:ring-[var(--ring)]"
        >
          <PanelRightOpen aria-hidden className="size-4" />
          Papers · {run.papers.length}
        </button>
      )}
      <Drawer open={open} onOpenChange={setOpen} side="right" ariaLabel="Research workspace" className="w-screen max-w-full">
        <div className="h-full overflow-y-auto p-4">
          <WorkspaceRail />
        </div>
      </Drawer>
    </>
  );
}

export default function App() {
  const narrow = useMedia("(max-width: 899px)");
  return (
    // beUI components can play UI sounds; Rezno keeps them off.
    <SoundProvider enabled={false}>
      <TooltipProvider>
        <div className="min-h-screen w-full bg-[var(--background)] text-[var(--foreground)] antialiased min-[900px]:h-screen min-[900px]:overflow-clip">
          <a
            href="#workspace"
            className="sr-only focus-visible:not-sr-only focus-visible:fixed focus-visible:left-3 focus-visible:top-3 focus-visible:z-50 focus-visible:rounded-[var(--radius-md)] focus-visible:border focus-visible:border-[var(--border)] focus-visible:bg-[var(--card)] focus-visible:px-3 focus-visible:py-2 focus-visible:text-sm focus-visible:ring-[3px] focus-visible:ring-[var(--ring)]"
          >
            Skip to workspace
          </a>
          <main className="mx-auto flex w-full max-w-[1680px] flex-col px-4 pb-6 pt-[10px] min-[900px]:h-full min-[900px]:overflow-clip min-[900px]:px-[26px] min-[900px]:pb-5">
            <Header />
            <div className="flex w-full flex-col gap-6 pt-4 min-[900px]:min-h-0 min-[900px]:flex-1 min-[900px]:flex-row min-[900px]:gap-8 min-[900px]:overflow-clip">
              <ConversationRail />
              {narrow ? <WorkspaceDrawer /> : <WorkspaceRail />}
            </div>
          </main>
          <Toasts />
        </div>
      </TooltipProvider>
    </SoundProvider>
  );
}
