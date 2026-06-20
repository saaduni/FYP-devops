/**
 * WebSocket message validation utilities
 * 
 * Validates incoming WebSocket messages to ensure they conform to the expected protocol.
 */

export interface BaseMessage {
  type: string;
  timestamp: string;
  [key: string]: any;
}

export interface DeploymentUpdate extends BaseMessage {
  type: 'status_update';
  deployment_id: string;
  status: string;
  progress: number;
  current_step: string;
  additional_data?: Record<string, any>;
}

export interface ErrorMessage extends BaseMessage {
  type: 'error';
  deployment_id: string;
  error_code: string;
  error_message: string;
  details?: Record<string, any>;
}

export interface CompletionMessage extends BaseMessage {
  type: 'completion';
  deployment_id: string;
  success: boolean;
  message: string;
  result?: Record<string, any>;
}

export interface ConnectionMessage extends BaseMessage {
  type: 'connection';
  message: string;
  deployment_id: string;
}

export interface PongMessage extends BaseMessage {
  type: 'pong';
}

export interface WarningMessage extends BaseMessage {
  type: 'warning';
  message: string;
}

/**
 * Validate base message structure
 */
export function validateBaseMessage(message: any): message is BaseMessage {
  if (!message || typeof message !== 'object') {
    console.warn('[Validator] Message is not an object:', message);
    return false;
  }

  if (!message.type || typeof message.type !== 'string') {
    console.warn('[Validator] Missing or invalid type field:', message);
    return false;
  }

  if (!message.timestamp || typeof message.timestamp !== 'string') {
    console.warn('[Validator] Missing or invalid timestamp field:', message);
    return false;
  }

  // Validate timestamp format (ISO 8601)
  try {
    const date = new Date(message.timestamp);
    if (isNaN(date.getTime())) {
      console.warn('[Validator] Invalid timestamp format:', message.timestamp);
      return false;
    }
  } catch (error) {
    console.warn('[Validator] Error parsing timestamp:', error);
    return false;
  }

  return true;
}

/**
 * Validate deployment update message
 */
export function validateDeploymentUpdate(message: any): message is DeploymentUpdate {
  if (!validateBaseMessage(message)) {
    return false;
  }

  if (message.type !== 'status_update') {
    return false;
  }

  if (!message.deployment_id || typeof message.deployment_id !== 'string') {
    console.warn('[Validator] Missing or invalid deployment_id:', message);
    return false;
  }

  if (!message.status || typeof message.status !== 'string') {
    console.warn('[Validator] Missing or invalid status:', message);
    return false;
  }

  if (typeof message.progress !== 'number' || message.progress < 0 || message.progress > 100) {
    console.warn('[Validator] Invalid progress value:', message.progress);
    return false;
  }

  if (message.current_step !== undefined && typeof message.current_step !== 'string') {
    console.warn('[Validator] Invalid current_step type:', message);
    return false;
  }

  if (message.additional_data !== undefined && typeof message.additional_data !== 'object') {
    console.warn('[Validator] Invalid additional_data type:', message);
    return false;
  }

  return true;
}

/**
 * Validate error message
 */
export function validateErrorMessage(message: any): message is ErrorMessage {
  if (!validateBaseMessage(message)) {
    return false;
  }

  if (message.type !== 'error') {
    return false;
  }

  if (!message.deployment_id || typeof message.deployment_id !== 'string') {
    console.warn('[Validator] Missing or invalid deployment_id:', message);
    return false;
  }

  if (!message.error_code || typeof message.error_code !== 'string') {
    console.warn('[Validator] Missing or invalid error_code:', message);
    return false;
  }

  if (!message.error_message || typeof message.error_message !== 'string') {
    console.warn('[Validator] Missing or invalid error_message:', message);
    return false;
  }

  if (message.details !== undefined && typeof message.details !== 'object') {
    console.warn('[Validator] Invalid details type:', message);
    return false;
  }

  return true;
}

/**
 * Validate completion message
 */
export function validateCompletionMessage(message: any): message is CompletionMessage {
  if (!validateBaseMessage(message)) {
    return false;
  }

  if (message.type !== 'completion') {
    return false;
  }

  if (!message.deployment_id || typeof message.deployment_id !== 'string') {
    console.warn('[Validator] Missing or invalid deployment_id:', message);
    return false;
  }

  if (typeof message.success !== 'boolean') {
    console.warn('[Validator] Missing or invalid success field:', message);
    return false;
  }

  if (!message.message || typeof message.message !== 'string') {
    console.warn('[Validator] Missing or invalid message field:', message);
    return false;
  }

  if (message.result !== undefined && typeof message.result !== 'object') {
    console.warn('[Validator] Invalid result type:', message);
    return false;
  }

  return true;
}

/**
 * Validate connection message
 */
export function validateConnectionMessage(message: any): message is ConnectionMessage {
  if (!validateBaseMessage(message)) {
    return false;
  }

  if (message.type !== 'connection') {
    return false;
  }

  if (!message.message || typeof message.message !== 'string') {
    console.warn('[Validator] Missing or invalid message field:', message);
    return false;
  }

  if (!message.deployment_id || typeof message.deployment_id !== 'string') {
    console.warn('[Validator] Missing or invalid deployment_id:', message);
    return false;
  }

  return true;
}

/**
 * Validate pong message
 */
export function validatePongMessage(message: any): message is PongMessage {
  if (!validateBaseMessage(message)) {
    return false;
  }

  if (message.type !== 'pong') {
    return false;
  }

  return true;
}

/**
 * Validate warning message
 */
export function validateWarningMessage(message: any): message is WarningMessage {
  if (!validateBaseMessage(message)) {
    return false;
  }

  if (message.type !== 'warning') {
    return false;
  }

  if (!message.message || typeof message.message !== 'string') {
    console.warn('[Validator] Missing or invalid message field:', message);
    return false;
  }

  return true;
}

/**
 * Validate any WebSocket message
 * 
 * Routes to specific validator based on message type
 */
export function validateWebSocketMessage(message: any): boolean {
  if (!validateBaseMessage(message)) {
    return false;
  }

  switch (message.type) {
    case 'status_update':
      return validateDeploymentUpdate(message);
    
    case 'error':
      return validateErrorMessage(message);
    
    case 'completion':
      return validateCompletionMessage(message);
    
    case 'connection':
      return validateConnectionMessage(message);
    
    case 'pong':
      return validatePongMessage(message);
    
    case 'warning':
      return validateWarningMessage(message);
    
    default:
      console.warn('[Validator] Unknown message type:', message.type);
      // Allow unknown types but log them
      return true;
  }
}

/**
 * Sanitize message for logging (remove sensitive data)
 */
export function sanitizeMessageForLogging(message: any): any {
  if (!message || typeof message !== 'object') {
    return message;
  }

  const sanitized = { ...message };

  // Remove potentially sensitive fields
  const sensitiveFields = ['token', 'password', 'secret', 'api_key', 'apiKey'];
  
  for (const field of sensitiveFields) {
    if (field in sanitized) {
      sanitized[field] = '***REDACTED***';
    }
  }

  // Recursively sanitize nested objects
  for (const key in sanitized) {
    if (typeof sanitized[key] === 'object' && sanitized[key] !== null) {
      sanitized[key] = sanitizeMessageForLogging(sanitized[key]);
    }
  }

  return sanitized;
}

/**
 * Parse and validate WebSocket message from raw data
 */
export function parseAndValidateMessage(data: string): BaseMessage | null {
  try {
    const message = JSON.parse(data);
    
    if (!validateWebSocketMessage(message)) {
      console.error('[Validator] Invalid message structure, discarding:', 
        sanitizeMessageForLogging(message));
      return null;
    }

    return message;
  } catch (error) {
    console.error('[Validator] Error parsing message:', error);
    return null;
  }
}
