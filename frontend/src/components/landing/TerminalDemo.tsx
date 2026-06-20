"use client";

import { useState, useEffect } from "react";

const TerminalDemo = () => {
  const [lines, setLines] = useState<string[]>([]);
  
  const terminalLines = [
    { text: "$ infroai deploy --app my-api", delay: 0 },
    { text: "🤖 Analyzing your codebase...", delay: 800 },
    { text: "✓ Detected: Node.js 20, PostgreSQL, Redis", delay: 1600 },
    { text: "✓ Generating Kubernetes manifests...", delay: 2400 },
    { text: "✓ Setting up auto-scaling (2-10 replicas)", delay: 3200 },
    { text: "✓ Configuring SSL certificates...", delay: 4000 },
    { text: "🚀 Deployed to https://my-api.infroai.app", delay: 4800 },
  ];

  useEffect(() => {
    setLines([]);
    terminalLines.forEach((line) => {
      setTimeout(() => {
        setLines(prev => [...prev, line.text]);
      }, line.delay);
    });
  }, []);

  return (
    <div className="terminal-window max-w-3xl mx-auto shadow-2xl shadow-primary/10">
      <div className="terminal-header">
        <div className="terminal-dot bg-red-500" />
        <div className="terminal-dot bg-yellow-500" />
        <div className="terminal-dot bg-green-500" />
        <span className="ml-4 text-sm text-muted-foreground font-mono">infroai</span>
      </div>
      <div className="terminal-body min-h-[200px]">
        {lines.map((line, index) => (
          <div 
            key={index} 
            className={`font-mono text-sm mb-2 ${
              line.startsWith('$') ? 'text-foreground' : 
              line.startsWith('✓') ? 'text-accent' : 
              line.startsWith('🤖') ? 'text-primary' : 
              line.startsWith('🚀') ? 'text-secondary' : 
              'text-muted-foreground'
            }`}
            style={{ 
              animation: 'fade-in 0.3s ease-out forwards',
            }}
          >
            {line}
          </div>
        ))}
        <span className="inline-block w-2 h-4 bg-foreground animate-pulse" />
      </div>
    </div>
  );
};

export default TerminalDemo;
