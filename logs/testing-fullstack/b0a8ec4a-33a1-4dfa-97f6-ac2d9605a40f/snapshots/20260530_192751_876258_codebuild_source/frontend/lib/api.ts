const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000"

export interface Conversation {
  id: number
  title: string
  model: string
  created_at: string
  updated_at: string
  messages: Message[]
}

export interface Message {
  id: number
  conversation_id: number
  role: string
  content: string
  created_at: string
}

export async function listConversations(): Promise<Conversation[]> {
  const r = await fetch(`${API_BASE}/conversations`)
  if (!r.ok) throw new Error("Failed to load conversations")
  return r.json()
}

export async function createConversation(
  title: string,
  model = "openai/gpt-4o-mini"
): Promise<Conversation> {
  const r = await fetch(`${API_BASE}/conversations`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ title, model }),
  })
  if (!r.ok) throw new Error("Failed to create conversation")
  return r.json()
}

export async function updateConversation(
  id: number,
  data: Partial<Conversation>
): Promise<Conversation> {
  const r = await fetch(`${API_BASE}/conversations/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  })
  if (!r.ok) throw new Error("Failed to update conversation")
  return r.json()
}

export async function deleteConversation(id: number): Promise<void> {
  const r = await fetch(`${API_BASE}/conversations/${id}`, { method: "DELETE" })
  if (!r.ok) throw new Error("Failed to delete conversation")
}

export async function sendMessageStream(
  message: string,
  conversationId: number | null,
  model: string,
  onChunk: (text: string, done: boolean, convId?: number) => void
) {
  const r = await fetch(`${API_BASE}/chat/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message, conversation_id: conversationId, model }),
  })
  if (!r.ok) throw new Error("Chat request failed")
  if (!r.body) throw new Error("No response body")

  const reader = r.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ""
  while (true) {
    const { value, done } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const lines = buffer.split("\n")
    buffer = lines.pop() || ""
    for (const line of lines) {
      if (!line.trim()) continue
      try {
        const obj = JSON.parse(line)
        onChunk(obj.content || "", obj.done || false, obj.conversation_id)
      } catch {
        // ignore malformed lines
      }
    }
  }
}
