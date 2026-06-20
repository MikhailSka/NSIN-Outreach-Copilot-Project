"use client";

import { useState } from "react";

import { Button } from "@/shared/components/ui/Button";

import type { Message } from "../../../types/tracking.types";
import { AddMessageModal } from "../../organisms/AddMessageModal";
import { ThreadPanel } from "../ThreadPanel";

interface ThreadSectionProps {
  conversationId: string;
  messages: Message[];
}

/**
 * FR-09 thread section: the verbatim ThreadPanel plus an "Add message" button
 * that opens the AddMessageModal (inbound or outbound). A thin client wrapper so
 * the workspace organism can stay a server component.
 */
export function ThreadSection({ conversationId, messages }: ThreadSectionProps) {
  const [adding, setAdding] = useState(false);

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-end">
        <Button
          type="button"
          variant="secondary"
          data-testid="add-message-button"
          onClick={() => setAdding(true)}
        >
          Add message
        </Button>
      </div>

      <ThreadPanel messages={messages} />

      <AddMessageModal
        conversationId={conversationId}
        open={adding}
        onClose={() => setAdding(false)}
      />
    </div>
  );
}
