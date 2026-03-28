"use client";

type Props = {
  status: string;
};

/**
 * Displays agent status in the header.
 * Empty string means idle (badge is hidden).
 *
 * States:
 *   "thinking"        — indigo, LLM is processing
 *   "using tool: X"   — amber, a tool is being invoked
 *   "error: ..."      — red, something went wrong
 */
export default function StatusBadge({ status }: Props) {
  if (!status) return null;

  const isToolUse = status.startsWith("using tool:");
  const isError = status.startsWith("error:");

  const colours = isError
    ? "bg-red-900/60 text-red-300 border border-red-700"
    : isToolUse
    ? "bg-amber-900/60 text-amber-300 border border-amber-700"
    : "bg-indigo-900/60 text-indigo-300 border border-indigo-700";

  const dotColour = isError
    ? "bg-red-400"
    : isToolUse
    ? "bg-amber-400"
    : "bg-indigo-400";

  return (
    <div className={`flex items-center gap-1.5 text-xs px-3 py-1 rounded-full font-medium ${colours}`}>
      <span className={`w-1.5 h-1.5 rounded-full animate-pulse ${dotColour}`} />
      {status}
    </div>
  );
}
