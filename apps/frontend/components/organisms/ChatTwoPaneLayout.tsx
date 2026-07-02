/**
 * ChatTwoPaneLayout.tsx — Organism: two-pane layout wrapper.
 *
 * Tasks: T3-07
 * Spec: /chat page two-pane layout — DocumentsSidebar (left) + ChatPanel (right).
 *
 * Props:
 *   projectId: string              — active project (forwarded to both panes)
 *   contextSourceUrls: string[]    — source_urls from the latest answer (forwarded to sidebar)
 *
 * Layout:
 *   - Desktop: side-by-side grid (sidebar ~280px fixed, chat fills remaining)
 *   - Narrow (<768px): sidebar stacks above chat (column direction)
 *
 * ORGANISM: composes DocumentsSidebar + ChatPanel.
 */

"use client";

import { DocumentsSidebar } from "@/components/organisms/DocumentsSidebar";
import { ChatPanel } from "@/components/organisms/ChatPanel";

// ---------------------------------------------------------------------------
// Props
// ---------------------------------------------------------------------------

interface ChatTwoPaneLayoutProps {
  projectId: string;
  contextSourceUrls: string[];
  /**
   * Optional callback forwarded to ChatPanel so the page can update
   * contextSourceUrls when a new answer arrives (T3-07).
   */
  onContextChange?: (sourceUrls: string[]) => void;
}

// ---------------------------------------------------------------------------
// Component
// ---------------------------------------------------------------------------

/**
 * ChatTwoPaneLayout — organism.
 * Renders the two-pane /chat layout: sidebar on the left, conversation on the right.
 * The sidebar receives contextSourceUrls to group "in-context" documents.
 * onContextChange is forwarded to ChatPanel to bubble up new answer source_urls.
 */
export function ChatTwoPaneLayout({
  projectId,
  contextSourceUrls,
  onContextChange,
}: ChatTwoPaneLayoutProps) {
  return (
    <div className="flex flex-col md:flex-row gap-4 h-full min-h-0">
      {/* Left rail — DocumentsSidebar */}
      <div
        data-testid="sidebar-rail"
        className="w-full md:w-[280px] md:shrink-0 min-h-0"
      >
        <DocumentsSidebar
          projectId={projectId}
          contextSourceUrls={contextSourceUrls}
        />
      </div>

      {/* Right pane — ChatPanel */}
      <div
        data-testid="chat-panel-container"
        className="flex-1 min-h-0 overflow-y-auto"
      >
        <ChatPanel projectId={projectId} onContextChange={onContextChange} />
      </div>
    </div>
  );
}
