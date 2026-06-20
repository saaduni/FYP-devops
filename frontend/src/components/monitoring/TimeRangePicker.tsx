'use client';

import * as React from 'react';
import { Button } from '@/components/ui/button';
import type { TimeRange } from '@/types';

interface TimeRangePickerProps {
  value: TimeRange;
  onChange: (value: TimeRange) => void;
}

const TIME_RANGES: { value: TimeRange; label: string }[] = [
  { value: '1h', label: '1h' },
  { value: '6h', label: '6h' },
  { value: '24h', label: '24h' },
  { value: '7d', label: '7d' },
  { value: '30d', label: '30d' },
];

/**
 * Time range picker for monitoring dashboard.
 * Requirements: 9.1
 */
export function TimeRangePicker({ value, onChange }: TimeRangePickerProps) {
  return (
    <div className="flex items-center gap-1 bg-[var(--background-secondary)] rounded-lg p-1">
      {TIME_RANGES.map(range => (
        <Button
          key={range.value}
          variant={value === range.value ? 'secondary' : 'ghost'}
          size="sm"
          onClick={() => onChange(range.value)}
          className="min-w-[40px]"
        >
          {range.label}
        </Button>
      ))}
    </div>
  );
}

TimeRangePicker.displayName = 'TimeRangePicker';
