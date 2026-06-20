"use client"

import { useState } from "react"
import { Plus, MessageSquare, Trash2, Pencil, Check, X } from "lucide-react"
import { Conversation } from "@/lib/api"

interface SidebarProps {
  conversations: Conversation[]
  activeId: number | null
  onSelect: (id: number) => void
  onNew: () => void
  onDelete: (id: number) => void
  onRename: (id: number, title: string) => void
}

export default function Sidebar({
  conversations,
  activeId,
  onSelect,
  onNew,
  onDelete,
  onRename,
}: SidebarProps) {
  const [editingId, setEditingId] = useState<number | null>(null)
  const [editTitle, setEditTitle] = useState("")

  const startRename = (conv: Conversation) => {
    setEditingId(conv.id)
    setEditTitle(conv.title)
  }

  const confirmRename = (id: number) => {
    if (editTitle.trim()) onRename(id, editTitle.trim())
    setEditingId(null)
  }

  return (
    <aside className="w-72 bg-surface-card border-r border-hairline flex flex-col h-full shrink-0">
      <div className="p-4 border-b border-hairline">
        <button
          onClick={onNew}
          className="w-full flex items-center justify-center gap-2 bg-primary hover:bg-primary-active text-on-primary rounded-lg px-4 py-2.5 text-sm font-medium transition-colors"
        >
          <Plus size={18} />
          New chat
        </button>
      </div>
      <div className="flex-1 overflow-y-auto p-2 space-y-1">
        {conversations.map((conv) => (
          <div
            key={conv.id}
            onClick={() => onSelect(conv.id)}
            className={`group flex items-center gap-2 rounded-md px-3 py-2 cursor-pointer transition-colors ${
              activeId === conv.id ? "bg-surface-cream-strong" : "hover:bg-surface-soft"
            }`}
          >
            <MessageSquare size={16} className="shrink-0 text-muted" />
            {editingId === conv.id ? (
              <div className="flex-1 flex items-center gap-1 min-w-0">
                <input
                  autoFocus
                  value={editTitle}
                  onChange={(e) => setEditTitle(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") confirmRename(conv.id)
                    if (e.key === "Escape") setEditingId(null)
                  }}
                  className="w-full text-sm bg-canvas rounded px-1.5 py-0.5 outline-none border border-hairline"
                />
                <button
                  onClick={(e) => {
                    e.stopPropagation()
                    confirmRename(conv.id)
                  }}
                  className="text-success hover:text-body-strong"
                >
                  <Check size={14} />
                </button>
                <button
                  onClick={(e) => {
                    e.stopPropagation()
                    setEditingId(null)
                  }}
                  className="text-error hover:text-body-strong"
                >
                  <X size={14} />
                </button>
              </div>
            ) : (
              <>
                <span className="flex-1 truncate text-sm text-body">{conv.title}</span>
                <div className="hidden group-hover:flex items-center gap-1 shrink-0">
                  <button
                    onClick={(e) => {
                      e.stopPropagation()
                      startRename(conv)
                    }}
                    className="text-muted-soft hover:text-body-strong p-1"
                  >
                    <Pencil size={14} />
                  </button>
                  <button
                    onClick={(e) => {
                      e.stopPropagation()
                      onDelete(conv.id)
                    }}
                    className="text-muted-soft hover:text-error p-1"
                  >
                    <Trash2 size={14} />
                  </button>
                </div>
              </>
            )}
          </div>
        ))}
        {conversations.length === 0 && (
          <div className="text-center py-8 text-muted-soft text-sm">No conversations yet</div>
        )}
      </div>
    </aside>
  )
}
