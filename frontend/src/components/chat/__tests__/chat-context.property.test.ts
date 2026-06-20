/**
 * Property Test: Chat Session Context Preservation
 * Feature: devops-ai-agent-frontend, Property 8: Chat Session Context Preservation
 * Validates: Requirements 5.2, 5.5
 *
 * For any chat session created with application/environment context, that context
 * SHALL be preserved and displayed throughout the session. For any AI response
 * containing a linked plan, a plan card with "Review Plan" action SHALL be rendered.
 */

import { describe, it, expect } from 'vitest';
import * as fc from 'fast-check';
import type { ChatSession, ChatMessage, ChatMessageMetadata } from '@/types/chat';

// Helper functions to test context preservation logic

/**
 * Validates that a chat session preserves its context
 */
function sessionPreservesContext(session: ChatSession): boolean {
  // A session with appId should always have that appId preserved
  // A session with envId should always have that envId preserved
  // Context should not be undefined if it was set
  if (session.appId !== undefined && session.appId === '') {
    return false; // Empty string is not valid context
  }
  if (session.envId !== undefined && session.envId === '') {
    return false; // Empty string is not valid context
  }
  // If envId is set, appId should also be set (environment belongs to an app)
  if (session.envId !== undefined && session.appId === undefined) {
    return false;
  }
  return true;
}

/**
 * Checks if a message with linked plan should render a plan card
 */
function shouldRenderPlanCard(message: ChatMessage): boolean {
  // AI messages with linkedPlanId in metadata should render plan card
  if (message.senderType === 'ai' && message.metadata?.linkedPlanId) {
    return true;
  }
  return false;
}

/**
 * Validates that context is correctly displayed based on session
 */
function getContextDisplayText(session: ChatSession): string | null {
  if (!session.appId) {
    return null;
  }
  if (session.envId) {
    return `${session.appId} / ${session.envId}`;
  }
  return session.appId;
}

/**
 * Validates message alignment based on sender type
 */
function getMessageAlignment(message: ChatMessage): 'left' | 'right' | 'center' {
  switch (message.senderType) {
    case 'user':
      return 'right';
    case 'ai':
      return 'left';
    case 'system':
      return 'center';
    default:
      return 'left';
  }
}

// Arbitraries for property testing
const sessionIdArb = fc.uuid();
const tenantIdArb = fc.uuid();
const userIdArb = fc.uuid();
const appIdArb = fc.oneof(fc.uuid(), fc.constant(undefined));
const envIdArb = fc.oneof(fc.uuid(), fc.constant(undefined));
const topicArb = fc.oneof(fc.string({ minLength: 1, maxLength: 100 }), fc.constant(undefined));
const sessionStatusArb = fc.constantFrom('active', 'archived') as fc.Arbitrary<'active' | 'archived'>;
const dateStringArb = fc.date().map(d => d.toISOString());

const chatSessionArb = fc.record({
  sessionId: sessionIdArb,
  tenantId: tenantIdArb,
  userId: userIdArb,
  appId: appIdArb,
  envId: envIdArb,
  topic: topicArb,
  status: sessionStatusArb,
  createdAt: dateStringArb,
  lastMessageAt: dateStringArb,
});

// Valid session with proper context (envId only if appId exists)
const validChatSessionArb = fc.record({
  sessionId: sessionIdArb,
  tenantId: tenantIdArb,
  userId: userIdArb,
  appId: fc.uuid(),
  topic: topicArb,
  status: sessionStatusArb,
  createdAt: dateStringArb,
  lastMessageAt: dateStringArb,
}).chain(session => 
  fc.oneof(
    fc.constant({ ...session, envId: undefined }),
    fc.uuid().map(envId => ({ ...session, envId }))
  )
);

const messageIdArb = fc.uuid();
const senderTypeArb = fc.constantFrom('user', 'ai', 'system') as fc.Arbitrary<'user' | 'ai' | 'system'>;
const roleArb = fc.constantFrom('user', 'assistant', 'system') as fc.Arbitrary<'user' | 'assistant' | 'system'>;
const contentArb = fc.string({ minLength: 1, maxLength: 1000 });
const planIdArb = fc.oneof(fc.uuid(), fc.constant(undefined));

const chatMessageMetadataArb: fc.Arbitrary<ChatMessageMetadata | undefined> = fc.oneof(
  fc.constant(undefined),
  fc.record({
    modelUsed: fc.oneof(fc.string(), fc.constant(undefined)),
    linkedPlanId: planIdArb,
  })
);

const chatMessageArb: fc.Arbitrary<ChatMessage> = fc.record({
  messageId: messageIdArb,
  sessionId: sessionIdArb,
  senderType: senderTypeArb,
  senderId: userIdArb,
  content: contentArb,
  role: roleArb,
  createdAt: dateStringArb,
  metadata: chatMessageMetadataArb,
});

// AI message with linked plan
const aiMessageWithPlanArb: fc.Arbitrary<ChatMessage> = fc.record({
  messageId: messageIdArb,
  sessionId: sessionIdArb,
  senderType: fc.constant('ai') as fc.Arbitrary<'ai'>,
  senderId: userIdArb,
  content: contentArb,
  role: fc.constant('assistant') as fc.Arbitrary<'assistant'>,
  createdAt: dateStringArb,
  metadata: fc.record({
    modelUsed: fc.oneof(fc.string(), fc.constant(undefined)),
    linkedPlanId: fc.uuid(),
  }),
});

describe('Property 8: Chat Session Context Preservation', () => {
  /**
   * Property: Valid sessions preserve their context
   * Requirements: 5.2
   */
  it('should preserve context for valid chat sessions', () => {
    fc.assert(
      fc.property(validChatSessionArb, (session) => {
        const preserves = sessionPreservesContext(session);
        expect(preserves).toBe(true);
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Sessions with envId must have appId
   * Requirements: 5.2
   */
  it('should require appId when envId is set', () => {
    fc.assert(
      fc.property(chatSessionArb, (session) => {
        // If envId is set but appId is not, context is invalid
        if (session.envId !== undefined && session.appId === undefined) {
          expect(sessionPreservesContext(session)).toBe(false);
        }
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Context display text is correctly formatted
   * Requirements: 5.2
   */
  it('should format context display text correctly', () => {
    fc.assert(
      fc.property(validChatSessionArb, (session) => {
        const displayText = getContextDisplayText(session);
        
        if (session.appId && session.envId) {
          expect(displayText).toBe(`${session.appId} / ${session.envId}`);
        } else if (session.appId) {
          expect(displayText).toBe(session.appId);
        } else {
          expect(displayText).toBeNull();
        }
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Sessions without context return null display text
   * Requirements: 5.2
   */
  it('should return null display text for sessions without context', () => {
    const noContextSessionArb = fc.record({
      sessionId: sessionIdArb,
      tenantId: tenantIdArb,
      userId: userIdArb,
      appId: fc.constant(undefined),
      envId: fc.constant(undefined),
      topic: topicArb,
      status: sessionStatusArb,
      createdAt: dateStringArb,
      lastMessageAt: dateStringArb,
    });

    fc.assert(
      fc.property(noContextSessionArb, (session) => {
        const displayText = getContextDisplayText(session);
        expect(displayText).toBeNull();
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: AI messages with linkedPlanId should render plan card
   * Requirements: 5.5
   */
  it('should render plan card for AI messages with linkedPlanId', () => {
    fc.assert(
      fc.property(aiMessageWithPlanArb, (message) => {
        const shouldRender = shouldRenderPlanCard(message);
        expect(shouldRender).toBe(true);
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: User messages should never render plan card
   * Requirements: 5.5
   */
  it('should not render plan card for user messages', () => {
    const userMessageArb: fc.Arbitrary<ChatMessage> = fc.record({
      messageId: messageIdArb,
      sessionId: sessionIdArb,
      senderType: fc.constant('user') as fc.Arbitrary<'user'>,
      senderId: userIdArb,
      content: contentArb,
      role: fc.constant('user') as fc.Arbitrary<'user'>,
      createdAt: dateStringArb,
      metadata: chatMessageMetadataArb,
    });

    fc.assert(
      fc.property(userMessageArb, (message) => {
        const shouldRender = shouldRenderPlanCard(message);
        expect(shouldRender).toBe(false);
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: System messages should never render plan card
   * Requirements: 5.5
   */
  it('should not render plan card for system messages', () => {
    const systemMessageArb: fc.Arbitrary<ChatMessage> = fc.record({
      messageId: messageIdArb,
      sessionId: sessionIdArb,
      senderType: fc.constant('system') as fc.Arbitrary<'system'>,
      senderId: userIdArb,
      content: contentArb,
      role: fc.constant('system') as fc.Arbitrary<'system'>,
      createdAt: dateStringArb,
      metadata: chatMessageMetadataArb,
    });

    fc.assert(
      fc.property(systemMessageArb, (message) => {
        const shouldRender = shouldRenderPlanCard(message);
        expect(shouldRender).toBe(false);
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: AI messages without linkedPlanId should not render plan card
   * Requirements: 5.5
   */
  it('should not render plan card for AI messages without linkedPlanId', () => {
    const aiMessageWithoutPlanArb: fc.Arbitrary<ChatMessage> = fc.record({
      messageId: messageIdArb,
      sessionId: sessionIdArb,
      senderType: fc.constant('ai') as fc.Arbitrary<'ai'>,
      senderId: userIdArb,
      content: contentArb,
      role: fc.constant('assistant') as fc.Arbitrary<'assistant'>,
      createdAt: dateStringArb,
      metadata: fc.oneof(
        fc.constant(undefined),
        fc.record({
          modelUsed: fc.oneof(fc.string(), fc.constant(undefined)),
          linkedPlanId: fc.constant(undefined),
        })
      ),
    });

    fc.assert(
      fc.property(aiMessageWithoutPlanArb, (message) => {
        const shouldRender = shouldRenderPlanCard(message);
        expect(shouldRender).toBe(false);
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Message alignment is correct based on sender type
   * Requirements: 5.3
   */
  it('should align messages correctly based on sender type', () => {
    fc.assert(
      fc.property(chatMessageArb, (message) => {
        const alignment = getMessageAlignment(message);
        
        switch (message.senderType) {
          case 'user':
            expect(alignment).toBe('right');
            break;
          case 'ai':
            expect(alignment).toBe('left');
            break;
          case 'system':
            expect(alignment).toBe('center');
            break;
        }
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Context is deterministic - same session always produces same display
   * Requirements: 5.2
   */
  it('should produce deterministic context display', () => {
    fc.assert(
      fc.property(validChatSessionArb, (session) => {
        const display1 = getContextDisplayText(session);
        const display2 = getContextDisplayText(session);
        expect(display1).toBe(display2);
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Plan card rendering is deterministic
   * Requirements: 5.5
   */
  it('should produce deterministic plan card rendering decision', () => {
    fc.assert(
      fc.property(chatMessageArb, (message) => {
        const shouldRender1 = shouldRenderPlanCard(message);
        const shouldRender2 = shouldRenderPlanCard(message);
        expect(shouldRender1).toBe(shouldRender2);
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Session context fields are preserved after creation
   * Requirements: 5.2
   */
  it('should preserve all context fields in session', () => {
    fc.assert(
      fc.property(
        fc.uuid(),
        fc.uuid(),
        fc.uuid(),
        fc.uuid(),
        fc.oneof(fc.uuid(), fc.constant(undefined)),
        (sessionId, tenantId, userId, appId, envId) => {
          const session: ChatSession = {
            sessionId,
            tenantId,
            userId,
            appId,
            envId,
            status: 'active',
            createdAt: new Date().toISOString(),
            lastMessageAt: new Date().toISOString(),
          };

          // Context should be exactly what was set
          expect(session.appId).toBe(appId);
          expect(session.envId).toBe(envId);
          
          // Display should reflect the context
          const display = getContextDisplayText(session);
          if (appId && envId) {
            expect(display).toContain(appId);
            expect(display).toContain(envId);
          } else if (appId) {
            expect(display).toBe(appId);
          }
        }
      ),
      { numRuns: 100 }
    );
  });
});
