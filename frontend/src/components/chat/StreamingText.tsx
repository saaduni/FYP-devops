'use client';

import React, { useState, useEffect, useRef } from 'react';
import { cn } from '@/lib/utils';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';

interface StreamingTextProps {
  text: string;
  speed?: number;
  onComplete?: () => void;
  className?: string;
}

/**
 * Typewriter effect for AI response streaming.
 * Smooth character-by-character reveal.
 * Requirements: 5.6
 */
export function StreamingText({
  text,
  speed = 20,
  onComplete,
  className,
}: StreamingTextProps) {
  const [displayedText, setDisplayedText] = useState('');
  const [isComplete, setIsComplete] = useState(false);
  const indexRef = useRef(0);
  const previousTextRef = useRef('');

  useEffect(() => {
    // If text changed and is longer, continue from where we were
    if (text.startsWith(previousTextRef.current)) {
      // Text was appended, continue streaming
      indexRef.current = previousTextRef.current.length;
    } else {
      // Text was replaced, start over
      indexRef.current = 0;
    }
    previousTextRef.current = text;

    // Initialize displayed text if starting fresh
    if (indexRef.current === 0 && displayedText !== '') {
      // Schedule reset for next tick to avoid sync setState in effect
      const resetTimer = setTimeout(() => {
        setDisplayedText('');
        setIsComplete(false);
      }, 0);
      return () => clearTimeout(resetTimer);
    }

    if (indexRef.current >= text.length) {
      // Schedule completion for next tick to avoid sync setState in effect
      const completeTimer = setTimeout(() => {
        setIsComplete(true);
        onComplete?.();
      }, 0);
      return () => clearTimeout(completeTimer);
    }

    const timer = setInterval(() => {
      if (indexRef.current < text.length) {
        // Add multiple characters at once for faster streaming
        const charsToAdd = Math.min(3, text.length - indexRef.current);
        const newText = text.slice(0, indexRef.current + charsToAdd);
        setDisplayedText(newText);
        indexRef.current += charsToAdd;
      } else {
        clearInterval(timer);
        setIsComplete(true);
        onComplete?.();
      }
    }, speed);

    return () => clearInterval(timer);
  }, [text, speed, onComplete, displayedText]);

  return (
    <div className={cn('text-sm text-[var(--text-primary)]', className)}>
      <div className="markdown-content">
        <ReactMarkdown
          remarkPlugins={[remarkGfm]}
          components={{
            p: ({node, ...props}) => <p className="my-2 leading-relaxed" {...props} />,
            strong: ({node, ...props}) => <strong className="font-semibold text-[var(--text-primary)]" {...props} />,
            em: ({node, ...props}) => <em className="italic" {...props} />,
            code: ({node, inline, ...props}: any) =>
              inline ? (
                <code className="px-1.5 py-0.5 rounded bg-[var(--background-tertiary)] text-[var(--accent-purple)] text-xs font-mono" {...props} />
              ) : (
                <code className="block p-3 rounded-lg bg-[var(--background-tertiary)] text-xs font-mono overflow-x-auto my-2" {...props} />
              ),
            pre: ({node, ...props}) => <pre className="my-2" {...props} />,
            ul: ({node, ...props}) => <ul className="my-2 ml-4 list-disc space-y-1" {...props} />,
            ol: ({node, ...props}) => <ol className="my-2 ml-4 list-decimal space-y-1" {...props} />,
            li: ({node, ...props}) => <li className="leading-relaxed" {...props} />,
            h1: ({node, ...props}) => <h1 className="text-lg font-semibold mt-4 mb-2" {...props} />,
            h2: ({node, ...props}) => <h2 className="text-base font-semibold mt-3 mb-2" {...props} />,
            h3: ({node, ...props}) => <h3 className="text-sm font-semibold mt-3 mb-1" {...props} />,
            blockquote: ({node, ...props}) => <blockquote className="border-l-4 border-[var(--accent-purple)] pl-4 my-2 italic text-[var(--text-secondary)]" {...props} />,
            table: ({node, ...props}) => <div className="overflow-x-auto my-2"><table className="min-w-full border-collapse" {...props} /></div>,
            th: ({node, ...props}) => <th className="border border-[var(--border-default)] px-3 py-2 bg-[var(--background-tertiary)] font-semibold text-left" {...props} />,
            td: ({node, ...props}) => <td className="border border-[var(--border-default)] px-3 py-2" {...props} />,
          }}
        >
          {displayedText}
        </ReactMarkdown>
      </div>
      {!isComplete && (
        <span className="inline-block w-2 h-4 ml-0.5 bg-[var(--text-primary)] animate-blink" />
      )}
    </div>
  );
}

/**
 * Hook for managing streaming text state
 * Handles incoming chunks from WebSocket
 */
export function useStreamingText() {
  const [streamingContent, setStreamingContent] = useState('');
  const [isStreaming, setIsStreaming] = useState(false);

  const startStreaming = () => {
    setStreamingContent('');
    setIsStreaming(true);
  };

  const appendChunk = (chunk: string) => {
    setStreamingContent((prev) => prev + chunk);
  };

  const completeStreaming = () => {
    setIsStreaming(false);
  };

  const resetStreaming = () => {
    setStreamingContent('');
    setIsStreaming(false);
  };

  return {
    streamingContent,
    isStreaming,
    startStreaming,
    appendChunk,
    completeStreaming,
    resetStreaming,
  };
}

export default StreamingText;
