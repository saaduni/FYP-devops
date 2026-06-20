import { cookies } from 'next/headers';
import type { ChatSession, ChatMessage } from '@/types';

const API_URL = process.env.API_URL || 'http://localhost:8000/api';

/**
 * Get the auth token from cookies
 */
async function getAuthToken(): Promise<string | undefined> {
  const cookieStore = await cookies();
  return cookieStore.get('auth_token')?.value;
}

/**
 * Fetch all chat sessions for the current user
 * Uses Next.js fetch with 30-second cache revalidation
 */
export async function getChatSessions(): Promise<ChatSession[]> {

  const token = await getAuthToken();

  if (!token) {
    throw new Error('Authentication required');
  }

  const response = await fetch(`${API_URL}/chat/sessions`, {
    headers: { 'Authorization': `Bearer ${token}` },
    next: { revalidate: 30, tags: ['chat-sessions'] },
  });

  if (!response.ok) {
    throw new Error('Failed to fetch chat sessions');
  }

  return response.json();
}

/**
 * Fetch a single chat session by ID
 */
export async function getChatSession(sessionId: string): Promise<ChatSession> {

  const token = await getAuthToken();

  if (!token) {
    throw new Error('Authentication required');
  }

  const response = await fetch(`${API_URL}/chat/sessions/${sessionId}`, {
    headers: { 'Authorization': `Bearer ${token}` },
    next: { tags: [`chat-session-${sessionId}`] },
  });

  if (!response.ok) {
    if (response.status === 404) {
      throw new Error('Chat session not found');
    }
    throw new Error('Failed to fetch chat session');
  }

  return response.json();
}

/**
 * Fetch messages for a chat session
 */
export async function getChatMessages(sessionId: string): Promise<ChatMessage[]> {

  const token = await getAuthToken();

  if (!token) {
    throw new Error('Authentication required');
  }

  const response = await fetch(`${API_URL}/chat/sessions/${sessionId}/messages`, {
    headers: { 'Authorization': `Bearer ${token}` },
    next: { tags: [`chat-messages-${sessionId}`], revalidate: 10 },
  });

  if (!response.ok) {
    throw new Error('Failed to fetch chat messages');
  }

  return response.json();
}
