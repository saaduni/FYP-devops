'use client';

import React, { createContext, useContext, useState, useCallback, useRef, useEffect } from 'react';

type Politeness = 'polite' | 'assertive' | 'off';

interface Announcement {
  id: string;
  message: string;
  politeness: Politeness;
}

interface LiveRegionContextValue {
  announce: (message: string, politeness?: Politeness) => void;
  announcePolite: (message: string) => void;
  announceAssertive: (message: string) => void;
}

const LiveRegionContext = createContext<LiveRegionContextValue | null>(null);

/**
 * Hook to access the announcement function
 * Requirements: 13.6
 */
export function useAnnounce() {
  const context = useContext(LiveRegionContext);
  if (!context) {
    throw new Error('useAnnounce must be used within an AnnouncementProvider');
  }
  return context;
}

interface AnnouncementProviderProps {
  children: React.ReactNode;
}

/**
 * Provider component for screen reader announcements
 * Requirements: 13.6
 */
export function AnnouncementProvider({ children }: AnnouncementProviderProps) {
  const [politeAnnouncement, setPoliteAnnouncement] = useState('');
  const [assertiveAnnouncement, setAssertiveAnnouncement] = useState('');
  const timeoutRef = useRef<NodeJS.Timeout | null>(null);

  const announce = useCallback((message: string, politeness: Politeness = 'polite') => {
    // Clear any pending timeout
    if (timeoutRef.current) {
      clearTimeout(timeoutRef.current);
    }

    if (politeness === 'assertive') {
      setAssertiveAnnouncement(message);
      // Clear after announcement
      timeoutRef.current = setTimeout(() => {
        setAssertiveAnnouncement('');
      }, 1000);
    } else if (politeness === 'polite') {
      setPoliteAnnouncement(message);
      // Clear after announcement
      timeoutRef.current = setTimeout(() => {
        setPoliteAnnouncement('');
      }, 1000);
    }
  }, []);

  const announcePolite = useCallback((message: string) => {
    announce(message, 'polite');
  }, [announce]);

  const announceAssertive = useCallback((message: string) => {
    announce(message, 'assertive');
  }, [announce]);

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      if (timeoutRef.current) {
        clearTimeout(timeoutRef.current);
      }
    };
  }, []);

  return (
    <LiveRegionContext.Provider value={{ announce, announcePolite, announceAssertive }}>
      {children}
      {/* Polite live region */}
      <div
        role="status"
        aria-live="polite"
        aria-atomic="true"
        className="sr-only"
      >
        {politeAnnouncement}
      </div>
      {/* Assertive live region */}
      <div
        role="alert"
        aria-live="assertive"
        aria-atomic="true"
        className="sr-only"
      >
        {assertiveAnnouncement}
      </div>
    </LiveRegionContext.Provider>
  );
}

interface LiveRegionProps {
  /** The message to announce */
  message: string;
  /** Politeness level: 'polite' waits for idle, 'assertive' interrupts */
  politeness?: Politeness;
  /** Whether to clear the message after announcing */
  clearAfter?: number;
  /** Additional CSS classes */
  className?: string;
}

/**
 * Live region component for screen reader announcements
 * Use for status updates, form validation, and other dynamic content
 * Requirements: 13.6
 */
export function LiveRegion({
  message,
  politeness = 'polite',
  clearAfter,
  className,
}: LiveRegionProps) {
  const [currentMessage, setCurrentMessage] = useState(message);

  useEffect(() => {
    setCurrentMessage(message);

    if (clearAfter && message) {
      const timeout = setTimeout(() => {
        setCurrentMessage('');
      }, clearAfter);
      return () => clearTimeout(timeout);
    }
  }, [message, clearAfter]);

  return (
    <div
      role={politeness === 'assertive' ? 'alert' : 'status'}
      aria-live={politeness}
      aria-atomic="true"
      className={className || 'sr-only'}
    >
      {currentMessage}
    </div>
  );
}

export default LiveRegion;
