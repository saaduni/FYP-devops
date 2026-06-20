'use client';

import { useState, useEffect } from 'react';
import styles from './page.module.css';

interface LogEntry {
  timestamp: string;
  type: 'info' | 'success' | 'error' | 'request' | 'response';
  message: string;
}

export default function Home() {
  const [logs, setLogs] = useState<LogEntry[]>([]);
  const [loading, setLoading] = useState<string | null>(null);

  useEffect(() => {
    console.log('🔍 Logging Test App Initialized');
    console.log('📊 Total logs:', logs.length);
    addLog('info', '🚀 Application started - Ready to log!');
  }, []);

  useEffect(() => {
    console.log('📊 Logs updated. Total count:', logs.length);
  }, [logs]);

  const addLog = (type: LogEntry['type'], message: string) => {
    const timestamp = new Date().toLocaleTimeString('en-US', { 
      hour12: false, 
      hour: '2-digit', 
      minute: '2-digit', 
      second: '2-digit',
      fractionalSecondDigits: 3
    });
    
    const logEntry = { timestamp, type, message };
    
    // Console logging with colors
    const colors = {
      info: 'color: #3b82f6',
      success: 'color: #10b981',
      error: 'color: #ef4444',
      request: 'color: #f59e0b',
      response: 'color: #8b5cf6'
    };
    
    console.log(`%c[${timestamp}] [${type.toUpperCase()}] ${message}`, colors[type]);
    
    setLogs(prev => {
      const newLogs = [...prev, logEntry];
      console.log('📝 Log added. New total:', newLogs.length);
      return newLogs;
    });
  };

  const handleButtonClick = async (buttonNumber: number, buttonName: string) => {
    const buttonId = `button${buttonNumber}`;
    
    console.log('='.repeat(80));
    console.log(`🖱️  BUTTON ${buttonNumber} CLICKED: "${buttonName}"`);
    console.log('='.repeat(80));
    
    addLog('info', `🖱️  Button ${buttonNumber} clicked: "${buttonName}"`);
    addLog('info', `   Preparing request to /api/${buttonId}`);
    
    setLoading(buttonId);
    
    try {
      console.log('📤 SENDING REQUEST');
      console.log('   URL:', `http://localhost:3001/api/${buttonId}`);
      console.log('   Method: POST');
      console.log('   Headers:', { 'Content-Type': 'application/json' });
      console.log('   Body:', { buttonName, clientTimestamp: new Date().toISOString() });
      
      addLog('request', `📤 Sending POST request to http://localhost:3001/api/${buttonId}`);
      addLog('info', `   Request headers: Content-Type: application/json`);
      
      const startTime = performance.now();
      
      const response = await fetch(`http://localhost:3001/api/${buttonId}`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ 
          buttonName,
          clientTimestamp: new Date().toISOString() 
        }),
      });
      
      const endTime = performance.now();
      const duration = (endTime - startTime).toFixed(2);
      
      console.log('📥 RESPONSE RECEIVED');
      console.log('   Duration:', duration, 'ms');
      console.log('   Status:', response.status, response.statusText);
      console.log('   OK:', response.ok);
      
      addLog('info', `   Response received in ${duration}ms`);
      addLog('info', `   Status: ${response.status} ${response.statusText}`);
      
      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }
      
      const data = await response.json();
      
      console.log('📦 RESPONSE DATA:', data);
      
      addLog('response', `📥 Response data received:`);
      addLog('info', `   ${JSON.stringify(data, null, 2)}`);
      addLog('success', `✅ ${buttonName} completed successfully!`);
      addLog('info', `   Server request number: ${data.requestNumber}`);
      addLog('info', `   Action: ${data.action}`);
      addLog('info', `   Message: ${data.message}`);
      
      console.log('✅ REQUEST COMPLETED SUCCESSFULLY');
      
    } catch (error) {
      console.error('❌ ERROR OCCURRED:', error);
      console.error('   Error type:', error instanceof Error ? error.constructor.name : typeof error);
      console.error('   Error message:', error instanceof Error ? error.message : String(error));
      
      addLog('error', `❌ Error occurred: ${error instanceof Error ? error.message : 'Unknown error'}`);
      addLog('error', `   Failed to complete ${buttonName}`);
      console.error('Fetch error:', error);
    } finally {
      setLoading(null);
      console.log('🏁 REQUEST CYCLE COMPLETE');
      console.log('='.repeat(80));
      
      addLog('info', `🏁 Request cycle complete for Button ${buttonNumber}`);
      addLog('info', '─'.repeat(80));
    }
  };

  const clearLogs = () => {
    console.log('🗑️  CLEARING ALL LOGS');
    addLog('info', '🗑️  Clearing all logs...');
    setTimeout(() => {
      setLogs([]);
      console.log('✅ Logs cleared');
    }, 100);
  };

  const getLogIcon = (type: LogEntry['type']) => {
    switch (type) {
      case 'info': return '📋';
      case 'success': return '✅';
      case 'error': return '❌';
      case 'request': return '📤';
      case 'response': return '📥';
      default: return '•';
    }
  };

  const getLogColor = (type: LogEntry['type']) => {
    switch (type) {
      case 'info': return '#3b82f6';
      case 'success': return '#10b981';
      case 'error': return '#ef4444';
      case 'request': return '#f59e0b';
      case 'response': return '#8b5cf6';
      default: return '#6b7280';
    }
  };

  return (
    <div className={styles.container}>
      <header className={styles.header}>
        <h1>🔍 Logging Test Application</h1>
        <p>Click buttons to see extensive logging in action</p>
      </header>

      <div className={styles.buttonGrid}>
        <button
          className={`${styles.button} ${styles.button1}`}
          onClick={() => handleButtonClick(1, 'Create User')}
          disabled={loading !== null}
        >
          {loading === 'button1' ? '⏳ Processing...' : '🔴 Button 1: Create User'}
        </button>

        <button
          className={`${styles.button} ${styles.button2}`}
          onClick={() => handleButtonClick(2, 'Fetch Data')}
          disabled={loading !== null}
        >
          {loading === 'button2' ? '⏳ Processing...' : '🟢 Button 2: Fetch Data'}
        </button>

        <button
          className={`${styles.button} ${styles.button3}`}
          onClick={() => handleButtonClick(3, 'Update Records')}
          disabled={loading !== null}
        >
          {loading === 'button3' ? '⏳ Processing...' : '🔵 Button 3: Update Records'}
        </button>

        <button
          className={`${styles.button} ${styles.button4}`}
          onClick={() => handleButtonClick(4, 'Generate Report')}
          disabled={loading !== null}
        >
          {loading === 'button4' ? '⏳ Processing...' : '🟡 Button 4: Generate Report'}
        </button>
      </div>

      <div className={styles.logSection}>
        <div className={styles.logHeader}>
          <h2>📝 Client Logs ({logs.length})</h2>
          <button className={styles.clearButton} onClick={clearLogs}>
            Clear Logs
          </button>
        </div>
        
        <div className={styles.logContainer}>
          {logs.length === 0 ? (
            <div className={styles.emptyLogs}>
              No logs yet. Click a button to start!
            </div>
          ) : (
            logs.map((log, index) => (
              <div 
                key={index} 
                className={styles.logEntry}
                style={{ borderLeftColor: getLogColor(log.type) }}
              >
                <span className={styles.logTimestamp}>{log.timestamp}</span>
                <span className={styles.logIcon}>{getLogIcon(log.type)}</span>
                <span className={styles.logType} style={{ color: getLogColor(log.type) }}>
                  [{log.type.toUpperCase()}]
                </span>
                <span className={styles.logMessage}>{log.message}</span>
              </div>
            ))
          )}
        </div>
      </div>

      <footer className={styles.footer}>
        <p>Server running on: <code>http://localhost:3001</code></p>
        <p>Check server terminal for backend logs</p>
      </footer>
    </div>
  );
}
