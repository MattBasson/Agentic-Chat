"use client";

import { useCallback, useRef, useState } from "react";
import ChatInput from "@/components/ChatInput";
import ChatWindow from "@/components/ChatWindow";
import StatusBadge from "@/components/StatusBadge";
import { streamChat } from "@/lib/stream";

export type Message = {
  id: string;
  role: "user" | "assistant";
  content: string;
  isStreaming?: boolean;
};

export default function HomePage() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [status, setStatus] = useState<string>("");
  const [isLoading, setIsLoading] = useState(false);
  const conversationId = useRef<string>(crypto.randomUUID());

  const handleSend = useCallback(
    async (text: string) => {
      if (!text.trim() || isLoading) return;

      const userMsg: Message = {
        id: crypto.randomUUID(),
        role: "user",
        content: text,
      };

      const assistantMsgId = crypto.randomUUID();
      const assistantMsg: Message = {
        id: assistantMsgId,
        role: "assistant",
        content: "",
        isStreaming: true,
      };

      setMessages((prev) => [...prev, userMsg, assistantMsg]);
      setStatus("thinking");
      setIsLoading(true);

      try {
        await streamChat({
          message: text,
          conversationId: conversationId.current,
          onStatus: (s) => setStatus(s),
          onToken: (token) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantMsgId
                  ? { ...m, content: m.content + token }
                  : m
              )
            );
          },
          onDone: () => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantMsgId ? { ...m, isStreaming: false } : m
              )
            );
            setStatus("");
            setIsLoading(false);
          },
          onError: (err) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantMsgId
                  ? { ...m, content: `Error: ${err}`, isStreaming: false }
                  : m
              )
            );
            setStatus("");
            setIsLoading(false);
          },
        });
      } catch (err) {
        setIsLoading(false);
        setStatus("");
      }
    },
    [isLoading]
  );

  return (
    <div className="flex flex-col h-screen max-w-3xl mx-auto px-4">
      {/* Header */}
      <header className="flex items-center justify-between py-4 border-b border-gray-800">
        <h1 className="text-lg font-semibold text-gray-100">Agentic Chat</h1>
        <StatusBadge status={status} />
      </header>

      {/* Message list */}
      <ChatWindow messages={messages} />

      {/* Input */}
      <div className="py-4">
        <ChatInput onSend={handleSend} disabled={isLoading} />
      </div>
    </div>
  );
}
