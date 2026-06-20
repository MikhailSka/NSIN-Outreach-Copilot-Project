import { Avatar } from "../../atoms/Avatar";
import type { Message } from "../../../types/tracking.types";

interface ThreadPanelProps {
  messages: Message[];
}

function formatWhen(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

/**
 * FR-09 verbatim thread rendered as a **chat** (UI-kit `.thread` / `.bubble`): each
 * email is its own 16px bubble with a tail — inbound "from them" on the left (neutral
 * glass, `rounded-tl-[5px]`), outbound "from me" on the right (violet `.accent-grad`,
 * `rounded-tr-[5px]`) — each paired with a 32px circle avatar (FR-02 / ADR-014).
 */
export function ThreadPanel({ messages }: ThreadPanelProps) {
  if (messages.length === 0) {
    return (
      <p data-testid="thread-empty" className="text-sm text-muted">
        No messages in this thread yet.
      </p>
    );
  }

  // Newest message on top, oldest at the bottom — the backend returns the thread
  // oldest-first, so render a reversed copy (never mutate the prop array).
  const ordered = [...messages].reverse();

  return (
    <ol data-testid="thread-panel" className="flex flex-col gap-4">
      {ordered.map((message) => {
        const inbound = message.direction === "inbound";
        return (
          <li
            key={message.id}
            data-testid={`thread-message-${message.id}`}
            data-direction={message.direction}
            className={`flex max-w-[86%] items-end gap-2.5 ${
              inbound ? "self-start" : "flex-row-reverse self-end"
            }`}
          >
            <Avatar label={inbound ? "TH" : "ME"} size="sm" accent={!inbound} />
            <div
              className={`min-w-0 rounded-[16px] px-3.5 py-2.5 text-[13.5px] leading-relaxed ${
                inbound
                  ? "rounded-tl-[5px] border border-line bg-glass text-fg-soft"
                  : "accent-grad rounded-tr-[5px] text-white shadow-[var(--shadow-accent)]"
              }`}
            >
              <div
                className={`mb-1 flex items-center gap-1.5 text-[11.5px] ${
                  inbound ? "text-muted" : "text-white/80"
                }`}
              >
                <span className="font-bold">{inbound ? "Them" : "Me"}</span>
                <span>· {message.channel}</span>
                <span>· {formatWhen(message.sentAt)}</span>
              </div>
              <p className="whitespace-pre-wrap [overflow-wrap:anywhere]">{message.body}</p>
            </div>
          </li>
        );
      })}
    </ol>
  );
}
