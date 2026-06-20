const express = require('express');
const cors = require('cors');
const morgan = require('morgan');
const winston = require('winston');

const app = express();
const PORT = process.env.PORT || 3001;

// Winston logger configuration
const logger = winston.createLogger({
  level: 'info',
  format: winston.format.combine(
    winston.format.timestamp({ format: 'YYYY-MM-DD HH:mm:ss' }),
    winston.format.colorize(),
    winston.format.printf(({ timestamp, level, message }) => {
      return `[${timestamp}] ${level}: ${message}`;
    })
  ),
  transports: [
    new winston.transports.Console()
  ]
});

// Middleware
app.use(cors());
app.use(express.json());

// Morgan HTTP request logger
app.use(morgan((tokens, req, res) => {
  const log = [
    '🌐 HTTP',
    tokens.method(req, res),
    tokens.url(req, res),
    tokens.status(req, res),
    tokens['response-time'](req, res), 'ms',
    '-',
    tokens.res(req, res, 'content-length'), 'bytes'
  ].join(' ');
  logger.info(log);
  return null;
}));

// Request counter
let requestCount = 0;

// Middleware to log every request
app.use((req, res, next) => {
  requestCount++;
  logger.info(`📨 Incoming request #${requestCount}`);
  logger.info(`   Method: ${req.method}`);
  logger.info(`   Path: ${req.path}`);
  logger.info(`   Headers: ${JSON.stringify(req.headers, null, 2)}`);
  if (Object.keys(req.body).length > 0) {
    logger.info(`   Body: ${JSON.stringify(req.body, null, 2)}`);
  }
  next();
});

// Response logger middleware
app.use((req, res, next) => {
  const originalSend = res.send;
  res.send = function(data) {
    logger.info(`📤 Sending response for ${req.method} ${req.path}`);
    logger.info(`   Status: ${res.statusCode}`);
    logger.info(`   Response: ${typeof data === 'string' ? data.substring(0, 200) : JSON.stringify(data).substring(0, 200)}`);
    originalSend.call(this, data);
  };
  next();
});

// Routes
app.get('/', (req, res) => {
  logger.info('🏠 Root endpoint accessed');
  res.json({ 
    message: 'Logging Test Server is running!',
    timestamp: new Date().toISOString(),
    requestCount 
  });
});

app.post('/api/button1', (req, res) => {
  logger.info('🔴 Button 1 endpoint triggered!');
  logger.info('   Processing Button 1 action...');
  logger.info('   Simulating some work...');
  
  setTimeout(() => {
    logger.info('   Button 1 processing complete!');
    res.json({ 
      button: 'Button 1',
      action: 'Create User',
      status: 'success',
      message: 'User created successfully',
      timestamp: new Date().toISOString(),
      requestNumber: requestCount
    });
  }, 100);
});

app.post('/api/button2', (req, res) => {
  logger.info('🟢 Button 2 endpoint triggered!');
  logger.info('   Processing Button 2 action...');
  logger.info('   Fetching data from database...');
  logger.info('   Data retrieved successfully!');
  
  setTimeout(() => {
    logger.info('   Button 2 processing complete!');
    res.json({ 
      button: 'Button 2',
      action: 'Fetch Data',
      status: 'success',
      message: 'Data fetched successfully',
      data: { items: 42, users: 15 },
      timestamp: new Date().toISOString(),
      requestNumber: requestCount
    });
  }, 150);
});

app.post('/api/button3', (req, res) => {
  logger.info('🔵 Button 3 endpoint triggered!');
  logger.info('   Processing Button 3 action...');
  logger.info('   Updating records...');
  logger.info('   Validating changes...');
  logger.info('   Committing to database...');
  
  setTimeout(() => {
    logger.info('   Button 3 processing complete!');
    res.json({ 
      button: 'Button 3',
      action: 'Update Records',
      status: 'success',
      message: 'Records updated successfully',
      updated: 7,
      timestamp: new Date().toISOString(),
      requestNumber: requestCount
    });
  }, 200);
});

app.post('/api/button4', (req, res) => {
  logger.info('🟡 Button 4 endpoint triggered!');
  logger.info('   Processing Button 4 action...');
  logger.info('   Generating report...');
  logger.info('   Calculating statistics...');
  logger.info('   Formatting output...');
  logger.info('   Report generation complete!');
  
  setTimeout(() => {
    logger.info('   Button 4 processing complete!');
    res.json({ 
      button: 'Button 4',
      action: 'Generate Report',
      status: 'success',
      message: 'Report generated successfully',
      reportId: `RPT-${Date.now()}`,
      timestamp: new Date().toISOString(),
      requestNumber: requestCount
    });
  }, 250);
});

// Error handling
app.use((err, req, res, next) => {
  logger.error(`❌ Error occurred: ${err.message}`);
  logger.error(`   Stack: ${err.stack}`);
  res.status(500).json({ 
    error: 'Internal Server Error',
    message: err.message 
  });
});

// 404 handler
app.use((req, res) => {
  logger.warn(`⚠️  404 Not Found: ${req.method} ${req.path}`);
  res.status(404).json({ 
    error: 'Not Found',
    path: req.path 
  });
});

// Start server
app.listen(PORT, () => {
  logger.info('='.repeat(60));
  logger.info('🚀 Logging Test Server Started!');
  logger.info(`   Port: ${PORT}`);
  logger.info(`   Environment: ${process.env.NODE_ENV || 'development'}`);
  logger.info(`   Time: ${new Date().toISOString()}`);
  logger.info('='.repeat(60));
});

// Graceful shutdown
process.on('SIGTERM', () => {
  logger.info('🛑 SIGTERM received, shutting down gracefully...');
  process.exit(0);
});

process.on('SIGINT', () => {
  logger.info('🛑 SIGINT received, shutting down gracefully...');
  process.exit(0);
});
