"use client"

import { User, Bot } from "lucide-react"

interface MessageBubbleProps {
  role: string
  content: string
}

export default function MessageBubble({ role, content }: MessageBubbleProps) {
  const isUser = role === "user"
  return (
    <div className={`flex gap-3 ${isUser ? "justify-end" : "justify-start"}`}>
      {!isUser && (
        <div className="w-7 h-7 rounded-full bg-surface-dark flex items-center justify-center shrink-0 mt-0.5">
          <Bot size={14} className="text-on-dark" />
        </div>
      )}
      <div
        className={`max-w-[80%] rounded-xl px-4 py-3 text-sm leading-relaxed whitespace-pre-wrap ${
          isUser
            ? "bg-primary text-on-primary rounded-tr-sm"
            : "bg-canvas border border-hairline text-body rounded-tl-sm"
        }`}
      >
        {content}
      </div>
      {isUser && (
        <div className="w-7 h-7 rounded-full bg-surface-cream-strong flex items-center justify-center shrink-0 mt-0.5">
          <User size={14} className="text-body-strong" />
        </div>
      )}
    </div>
  )
}
