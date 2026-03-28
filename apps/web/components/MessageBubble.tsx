"use client";

import type { Message } from "@/app/page";

type Props = {
  message: Message;
};

export default function MessageBubble({ message }: Props) {
  const isUser = message.role === "user";

  return (
    <div className={`flex ${isUser ? "justify-end" : "justify-start"}`}>
      <div
        className={`
          max-w-[80%] rounded-2xl px-4 py-3 text-sm leading-relaxed whitespace-pre-wrap
          ${isUser
            ? "bg-indigo-600 text-white rounded-br-sm"
            : "bg-gray-800 text-gray-100 rounded-bl-sm"
          }
          ${message.isStreaming ? "cursor-blink" : ""}
        `}
      >
        {message.content || (message.isStreaming ? "" : "…")}
      </div>
    </div>
  );
}
