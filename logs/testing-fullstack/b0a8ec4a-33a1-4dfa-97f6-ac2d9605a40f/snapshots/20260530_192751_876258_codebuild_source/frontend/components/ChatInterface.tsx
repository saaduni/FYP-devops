"use client"

import { useState, useRef, useEffect, FormEvent } from "react"
import { Send, Loader2 } from "lucide-react"
import Sidebar from "./Sidebar"
import MessageBubble from "./MessageBubble"
import {
  listConversations,
  createConversation,
  updateConversation,
  deleteConversation,
  sendMessageStream,
  Conversation,
} from "@/lib/api"

const MODELS = [
  { label: "GPT-4o Mini", value: "openai/gpt-4o-mini" },
  { label: "GPT-4o", value: "openai/gpt-4o" },
  { label: "Claude 3.5 Sonnet", value: "anthropic/claude-3.5-sonnet" },
  { label: "Claude 3 Opus", value: "anthropic/claude-3-opus" },
  { label: "Gemini 1.5 Pro", value: "google/gemini-1.5-pro" },
]

export default function ChatInterface() {
  const [conversations, setConversations] = useState<Conversation[]>([])
  const [activeId, setActiveId] = useState<number | null>(null)
  const [input, setInput] = useState("")
  const [loading, setLoading] = useState(false)
  const [streamingText, setStreamingText] = useState("")
  const [selectedModel, setSelectedModel] = useState(MODELS[0].value)
  const messagesEndRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    loadConversations()
  }, [])

  const activeConversation = conversations.find((c) => c.id === activeId) || null

  const messages = activeConversation?.messages || []

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" })
  }, [messages, streamingText])

  async function loadConversations() {
    try {
      const data = await listConversations()
      setConversations(data)
      if (data.length > 0 && !activeId) setActiveId(data[0].id)
    } catch (e) {
      console.error(e)
    }
  }

  async function handleNew() {
    try {
      const conv = await createConversation("New chat", selectedModel)
      setConversations((prev) => [conv, ...prev])
      setActiveId(conv.id)
      setStreamingText("")
      setInput("")
    } catch (e) {
      alert("Failed to create conversation")
    }
  }

  async function handleDelete(id: number) {
    if (!confirm("Delete this conversation?")) return
    try {
      await deleteConversation(id)
      setConversations((prev) => prev.filter((c) => c.id !== id))
      if (activeId === id) setActiveId(null)
    } catch (e) {
      alert("Failed to delete")
    }
  }

  async function handleRename(id: number, title: string) {
    try {
      await updateConversation(id, { title })
      setConversations((prev) => prev.map((c) => (c.id === id ? { ...c, title } : c)))
    } catch (e) {
      alert("Failed to rename")
    }
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault()
    if (!input.trim() || loading) return
    const text = input.trim()
    setInput("")
    setLoading(true)
    setStreamingText("")

    let convId = activeId
    try {
      if (!convId) {
        const conv = await createConversation(text.slice(0, 50), selectedModel)
        convId = conv.id
        setConversations((prev) => [conv, ...prev])
        setActiveId(conv.id)
      } else {
        setConversations((prev) =>
          prev.map((c) =>
            c.id === convId
              ? {
                  ...c,
                  messages: [
                    ...c.messages,
                    {
                      id: Date.now(),
                      conversation_id: convId,
                      role: "user",
                      content: text,
                      created_at: new Date().toISOString(),
                    },
                  ],
                }
              : c
          )
        )
      }

      await sendMessageStream(text, convId, selectedModel, (chunk, done, newConvId) => {
        if (done) {
          setLoading(false)
          setStreamingText("")
          if (newConvId) setActiveId(newConvId)
          loadConversations()
          return
        }
        setStreamingText((prev) => prev + chunk)
      })
    } catch (err) {
      setLoading(false)
      alert("Chat failed: " + (err as Error).message)
    }
  }

  return (
    <div className="flex h-screen bg-canvas">
      <Sidebar
        conversations={conversations}
        activeId={activeId}
        onSelect={setActiveId}
        onNew={handleNew}
        onDelete={handleDelete}
        onRename={handleRename}
      />
      <main className="flex-1 flex flex-col min-w-0">
        <header className="h-14 border-b border-hairline flex items-center justify-between px-6 bg-canvas shrink-0">
          <h1 className="text-sm font-medium text-body-strong">
            {activeConversation ? activeConversation.title : "Chatbot"}
          </h1>
          <div className="flex items-center gap-2">
            <span className="text-xs text-muted">Model</span>
            <select
              value={selectedModel}
              onChange={(e) => setSelectedModel(e.target.value)}
              className="text-xs bg-surface-soft border border-hairline rounded-md px-2 py-1 outline-none text-body-strong"
            >
              {MODELS.map((m) => (
                <option key={m.value} value={m.value}>
                  {m.label}
                </option>
              ))}
            </select>
          </div>
        </header>

        <div className="flex-1 overflow-y-auto px-6 py-6 space-y-5">
          {messages.length === 0 && !streamingText && !loading && (
            <div className="flex flex-col items-center justify-center h-full text-center space-y-4">
              <div className="w-12 h-12 rounded-full bg-surface-card flex items-center justify-center">
                <span className="text-2xl">&#10022;</span>
              </div>
              <h2 className="text-2xl font-display text-ink">How can I help you today?</h2>
              <p className="text-sm text-muted max-w-sm">
                Start a conversation or pick a model from the top-right menu. Your chats are saved
                automatically.
              </p>
            </div>
          )}
          {messages.map((msg) => (
            <MessageBubble key={msg.id} role={msg.role} content={msg.content} />
          ))}
          {streamingText && <MessageBubble role="assistant" content={streamingText} />}
          {loading && !streamingText && (
            <div className="flex gap-3">
              <div className="w-7 h-7 rounded-full bg-surface-dark flex items-center justify-center shrink-0">
                <span className="text-on-dark text-xs">AI</span>
              </div>
              <div className="bg-canvas border border-hairline rounded-xl rounded-tl-sm px-4 py-3 flex items-center gap-1">
                <span className="w-1.5 h-1.5 bg-muted rounded-full typing-dot"></span>
                <span className="w-1.5 h-1.5 bg-muted rounded-full typing-dot"></span>
                <span className="w-1.5 h-1.5 bg-muted rounded-full typing-dot"></span>
              </div>
            </div>
          )}
          <div ref={messagesEndRef} />
        </div>

        <form onSubmit={handleSubmit} className="p-4 border-t border-hairline shrink-0 bg-canvas">
          <div className="max-w-3xl mx-auto flex items-end gap-2 bg-surface-soft border border-hairline rounded-xl px-3 py-2.5 focus-within:border-primary transition-colors">
            <textarea
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault()
                  handleSubmit(e)
                }
              }}
              placeholder="Ask anything..."
              rows={1}
              className="flex-1 bg-transparent outline-none resize-none text-sm text-body placeholder:text-muted-soft max-h-40 py-1.5"
              style={{ minHeight: "24px" }}
            />
            <button
              type="submit"
              disabled={!input.trim() || loading}
              className="shrink-0 w-8 h-8 flex items-center justify-center rounded-lg bg-primary text-on-primary disabled:bg-primary-disabled disabled:text-muted transition-colors"
            >
              {loading ? <Loader2 size={16} className="animate-spin" /> : <Send size={16} />}
            </button>
          </div>
          <p className="text-center text-[11px] text-muted-soft mt-2">
            Powered by OpenRouter. Responses may be inaccurate.
          </p>
        </form>
      </main>
    </div>
  )
}
