import { PlusIcon } from "@/shared/components/icons/NavIcons";

import { GmailSyncButton } from "../../molecules/GmailSyncButton";
import { NewConversationButton } from "../../molecules/NewConversationButton";
import { FetchMoreModal } from "../FetchMoreModal";

interface PageActionsProps {
  /** Gmail is connected (a token is held). */
  gmailConnected: boolean;
  /** At least one sync has run (history imported). */
  gmailBackfilled: boolean;
}

/**
 * The per-page action group that used to live in the app bar: New message, plus
 * the Gmail actions when relevant — once history has been imported, the repeatable
 * "Fetch more" + Sync Gmail buttons. The FIRST-sync "Import history" is intentionally
 * NOT here: it's surfaced as a prominent banner ({@link FetchMoreModal} `variant="banner"`)
 * so the one-time catch-up import is an unmissable notice rather than a small button.
 * Rendered on the pages where these actions make sense (dashboard, conversations).
 */
export function PageActions({ gmailConnected, gmailBackfilled }: PageActionsProps) {
  return (
    <div data-testid="page-actions" className="flex flex-wrap items-center gap-2.5">
      <NewConversationButton icon={<PlusIcon />} />
      {gmailConnected && gmailBackfilled ? <FetchMoreModal mode="more" /> : null}
      {gmailConnected && gmailBackfilled ? <GmailSyncButton /> : null}
    </div>
  );
}
