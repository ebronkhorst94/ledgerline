import type { ReactNode } from "react";
import { RecentConversations } from "@/features/conversations/components/recent-conversations";
import { ActiveDataset } from "@/features/workspace/components/active-dataset";
import { SidebarProvider } from "../sidebar-context";
import { NewQuestionLink } from "./new-question-link";
import { Sidebar } from "./sidebar";
import { SidebarHeader } from "./sidebar-header";
import { SidebarInset } from "./sidebar-inset";
import { TopBar } from "./top-bar";

export const MAIN_CONTENT_ID = "main-content";

export function AppShell({ children }: { children: ReactNode }) {
  return (
    <SidebarProvider>
      <a
        href={`#${MAIN_CONTENT_ID}`}
        className="sr-only rounded-control bg-ink px-3 py-2 text-sm font-medium text-white hover:text-white focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50"
      >
        Skip to content
      </a>
      <div className="flex min-h-dvh">
        <Sidebar>
          <SidebarHeader />
          <NewQuestionLink />
          <RecentConversations />
          <ActiveDataset />
        </Sidebar>
        <SidebarInset>
          <TopBar />
          <main id={MAIN_CONTENT_ID} tabIndex={-1} className="flex flex-1 flex-col outline-none">
            {children}
          </main>
        </SidebarInset>
      </div>
    </SidebarProvider>
  );
}
