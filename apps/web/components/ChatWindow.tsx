"use client";

import { useEffect, useRef } from "react";
import type { Message } from "@/app/page";
import MessageBubble from "./MessageBubble";

type Props = {
  messages: Message[];
};

export default function ChatWindow({ messages }: Props) {
  const bottomRef = useRef<HTMLDivElement>(null);

  // Auto-scroll to bottom as new tokens arrive
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  return (
    <div className="flex-1 overflow-y-auto chat-scroll py-4 space-y-4">
      {messages.length === 0 && (
        <div className="flex flex-col items-center justify-center h-full text-gray-500 text-sm gap-2 mt-24">
          <p className="text-2xl">💬</p>
          <p>Send a message to start chatting.</p>
          <p className="text-xs text-gray-600">
            Try: &ldquo;What time is it?&rdquo; or &ldquo;Search my docs for Ollama&rdquo;
          </p>
        </div>
      )}
      {messages.map((msg) => (
        <MessageBubble key={msg.id} message={msg} />
      ))}
      <div ref={bottomRef} />
    </div>
  );
}
