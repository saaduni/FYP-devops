'use server';

import { cookies } from 'next/headers';
import { revalidatePath } from 'next/cache';
import type { ChatSession, ChatMessage } from '@/types';

const API_URL = process.env.API_URL || process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000/api';

export interface ActionResult<T = void> {
  success: boolean;
  data?: T;
  error?: string;
}

/**
 * Get the auth token from cookies
 */
async function getAuthToken(): Promise<string | undefined> {
  const cookieStore = await cookies();
  return cookieStore.get('auth_token')?.value;
}

/**
 * Create a new chat session
 * Optionally scoped to an application and environment
 */
export async function createChatSession(
  appId?: string,
  envId?: string,
  topic?: string
): Promise<ActionResult<ChatSession>> {
  // Handle mock mode

  const token = await getAuthToken();

  if (!token) {
    return { success: false, error: 'Authentication required' };
  }

  try {
    const response = await fetch(`${API_URL}/chat/sessions`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${token}`,
      },
      body: JSON.stringify({
        appId: appId || undefined,
        envId: envId || undefined,
        topic: topic || undefined,
      }),
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      return {
        success: false,
        error: errorData.message || 'Failed to create chat session'
      };
    }

    const session: ChatSession = await response.json();

    revalidatePath('/chat');

    return { success: true, data: session };
  } catch (error) {
    return {
      success: false,
      error: 'An error occurred while creating the chat session'
    };
  }
}

/**
 * Send a message in a chat session
 * Note: For real-time streaming, use WebSocket instead
 */
export async function sendMessage(
  sessionId: string,
  content: string
): Promise<ActionResult<ChatMessage>> {
  if (!sessionId || !content) {
    return { success: false, error: 'Session ID and message content are required' };
  }

  // Handle mock mode

  const token = await getAuthToken();

  if (!token) {
    return { success: false, error: 'Authentication required' };
  }

  try {
    const response = await fetch(`${API_URL}/chat/sessions/${sessionId}/messages`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${token}`,
      },
      body: JSON.stringify({ content }),
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      return {
        success: false,
        error: errorData.message || 'Failed to send message'
      };
    }

    const message: ChatMessage = await response.json();

    revalidatePath(`/chat/${sessionId}`);

    return { success: true, data: message };
  } catch (error) {
    return {
      success: false,
      error: 'An error occurred while sending the message'
    };
  }
}

/**
 * Archive a chat session
 */
export async function archiveChatSession(sessionId: string): Promise<ActionResult> {
  if (!sessionId) {
    return { success: false, error: 'Session ID is required' };
  }

  // Handle mock mode

  const token = await getAuthToken();

  if (!token) {
    return { success: false, error: 'Authentication required' };
  }

  try {
    const response = await fetch(`${API_URL}/chat/sessions/${sessionId}/archive`, {
      method: 'POST',
      headers: {
        'Authorization': `Bearer ${token}`,
      },
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      return {
        success: false,
        error: errorData.message || 'Failed to archive chat session'
      };
    }

    revalidatePath('/chat');

    return { success: true };
  } catch (error) {
    return {
      success: false,
      error: 'An error occurred while archiving the chat session'
    };
  }
}

/**
 * Delete a chat session
 */
export async function deleteChatSession(sessionId: string): Promise<ActionResult> {
  if (!sessionId) {
    return { success: false, error: 'Session ID is required' };
  }

  // Handle mock mode

  const token = await getAuthToken();

  if (!token) {
    return { success: false, error: 'Authentication required' };
  }

  try {
    const response = await fetch(`${API_URL}/chat/sessions/${sessionId}`, {
      method: 'DELETE',
      headers: {
        'Authorization': `Bearer ${token}`,
      },
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      return {
        success: false,
        error: errorData.message || 'Failed to delete chat session'
      };
    }

    revalidatePath('/chat');

    return { success: true };
  } catch (error) {
    return {
      success: false,
      error: 'An error occurred while deleting the chat session'
    };
  }
}

/**
 * Update chat session context (app/environment)
 */
export async function updateChatContext(
  sessionId: string,
  appId?: string,
  envId?: string
): Promise<ActionResult<ChatSession>> {
  if (!sessionId) {
    return { success: false, error: 'Session ID is required' };
  }

  // Handle mock mode

  const token = await getAuthToken();

  if (!token) {
    return { success: false, error: 'Authentication required' };
  }

  try {
    const response = await fetch(`${API_URL}/chat/sessions/${sessionId}`, {
      method: 'PATCH',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${token}`,
      },
      body: JSON.stringify({
        appId: appId || null,
        envId: envId || null,
      }),
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      return {
        success: false,
        error: errorData.message || 'Failed to update chat context'
      };
    }

    const session: ChatSession = await response.json();

    revalidatePath(`/chat/${sessionId}`);

    return { success: true, data: session };
  } catch (error) {
    return {
      success: false,
      error: 'An error occurred while updating the chat context'
    };
  }
}
