# 🔍 Logging Test Application

A full-stack application designed to demonstrate extensive logging on both client and server sides.

## 📁 Structure

```
logging-test-app/
├── client/          # Next.js frontend
│   ├── app/
│   │   ├── page.tsx
│   │   ├── page.module.css
│   │   ├── layout.tsx
│   │   └── globals.css
│   ├── package.json
│   └── next.config.js
│
└── server/          # Express.js backend
    ├── server.js
    ├── package.json
    └── .env
```

## 🚀 Quick Start

### 1. Install Dependencies

**Server:**
```bash
cd server
npm install
```

**Client:**
```bash
cd client
npm install
```

### 2. Start the Applications

**Terminal 1 - Start Server:**
```bash
cd server
npm start
# or for development with auto-reload:
npm run dev
```

**Terminal 2 - Start Client:**
```bash
cd client
npm run dev
```

### 3. Access the Application

Open your browser to: `http://localhost:3000`

## 🎯 Features

### Client (Next.js)
- 4 interactive buttons that trigger API calls
- Real-time client-side logging display
- Detailed request/response logging
- Color-coded log types (info, success, error, request, response)
- Timestamps for every log entry
- Console logging for debugging

### Server (Express.js)
- Winston logger for structured logging
- Morgan for HTTP request logging
- Detailed request/response logging
- Color-coded terminal output
- Request counter
- Graceful shutdown handling

## 🔘 Button Actions

1. **Button 1 (Red)** - Create User
   - Simulates user creation
   - 100ms processing time

2. **Button 2 (Green)** - Fetch Data
   - Simulates data fetching
   - 150ms processing time

3. **Button 3 (Blue)** - Update Records
   - Simulates record updates
   - 200ms processing time

4. **Button 4 (Yellow)** - Generate Report
   - Simulates report generation
   - 250ms processing time

## 📝 Logging Details

### Client Logs Include:
- Button click events
- Request preparation
- HTTP request details
- Response timing
- Response data
- Success/error messages
- Request cycle completion

### Server Logs Include:
- HTTP method and URL
- Request headers
- Request body
- Response status
- Response data
- Processing steps
- Error details (if any)

## 🛠️ Technologies

- **Frontend:** Next.js 14, React 18, TypeScript
- **Backend:** Express.js, Winston, Morgan, CORS
- **Styling:** CSS Modules

## 📊 Log Types

- 📋 **INFO** - General information
- ✅ **SUCCESS** - Successful operations
- ❌ **ERROR** - Error messages
- 📤 **REQUEST** - Outgoing requests
- 📥 **RESPONSE** - Incoming responses

## 🔧 Configuration

### Server Port
Default: `3001`
Change in `server/.env`:
```
PORT=3001
```

### Client Port
Default: `3000`
Change with Next.js CLI:
```bash
npm run dev -- -p 3001
```

## 📦 Dependencies

### Server
- express: Web framework
- cors: Cross-origin resource sharing
- morgan: HTTP request logger
- winston: Logging library
- nodemon: Development auto-reload

### Client
- next: React framework
- react: UI library
- react-dom: React DOM renderer
- typescript: Type safety

## 🎨 UI Features

- Gradient background
- Responsive button grid
- Scrollable log container
- Color-coded log entries
- Clear logs button
- Loading states
- Disabled state during requests

## 🐛 Debugging

Both client and server provide extensive logging:

1. **Client logs** appear in:
   - The UI log panel
   - Browser console (F12)

2. **Server logs** appear in:
   - Terminal where server is running

## 📄 License

MIT
