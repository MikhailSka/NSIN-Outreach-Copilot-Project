"use client";

import { useState, type ReactNode } from "react";

import { Button, type ButtonVariant } from "@/shared/components/ui/Button";

import { NewConversationModal } from "../../organisms/NewConversationModal";

interface NewConversationButtonProps {
  /** Button label. Defaults to "New message". */
  label?: string;
  /** Visual variant of the trigger button. */
  variant?: ButtonVariant;
  /** Optional leading icon (purely decorative). */
  icon?: ReactNode;
}

/**
 * The primary capture entry point: a button that opens the NewConversationModal.
 * Owns the modal open/close state so callers (the dashboard, conversations page)
 * can drop it in without managing state themselves.
 */
export function NewConversationButton({
  label = "New message",
  variant = "primary",
  icon,
}: NewConversationButtonProps) {
  const [open, setOpen] = useState(false);

  return (
    <>
      <Button
        type="button"
        variant={variant}
        data-testid="new-message-button"
        onClick={() => setOpen(true)}
      >
        {icon}
        {label}
      </Button>
      <NewConversationModal open={open} onClose={() => setOpen(false)} />
    </>
  );
}
