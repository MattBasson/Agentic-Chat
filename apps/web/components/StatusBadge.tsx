"use client";

type Props = {
  status: string;
};

/**
 * Displays agent status in the header.
 * Empty string means idle (badge is hidden).
 */
export default function StatusBadge({ status }: Props) {
  if (!status) return null;

  const isToolUse = status.startsWith("using tool:");

  return (
    <div
      className={`
        flex items-center gap-1.5 text-xs px-3 py-1 rounded-full font-medium
        ${isToolUse
          ? "bg-amber-900/60 text-amber-300 border border-amber-700"
          : "bg-indigo-900/60 text-indigo-300 border border-indigo-700"
        }
      `}
    >
      {/* Pulsing dot */}
      <span
        className={`w-1.5 h-1.5 rounded-full animate-pulse ${
          isToolUse ? "bg-amber-400" : "bg-indigo-400"
        }`}
      />
      {status}
    </div>
  );
}
