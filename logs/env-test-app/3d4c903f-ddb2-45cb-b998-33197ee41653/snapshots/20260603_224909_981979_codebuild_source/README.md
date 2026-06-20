# Environment Variables Test App

A simple Next.js application designed to test environment variables implementation and logging in the deployment system.

## Purpose

This app helps verify that:
1. Environment variables are properly injected during deployment
2. Variables are accessible in the deployed application
3. Logging shows environment variable injection
4. Secrets are properly masked

## Features

- ✅ Displays all environment variables on the page
- ✅ Logs environment variables to console (visible in deployment logs)
- ✅ Masks sensitive values (API keys, database URLs)
- ✅ Shows deployment status and configuration
- ✅ Beautiful, responsive UI

## Environment Variables

The app expects these environment variables:

### Required
- `PORT` - Server port (default: 3000)
- `NODE_ENV` - Environment (development/production)

### Optional
- `APP_NAME` - Application name
- `APP_VERSION` - Application version
- `API_URL` - API endpoint URL
- `API_KEY` - API key (will be masked)
- `DATABASE_URL` - Database connection string (will be masked)
- `ENABLE_ANALYTICS` - Enable analytics (true/false)
- `ENABLE_DEBUG` - Enable debug mode (true/false)

## Local Development

### Install Dependencies
```bash
npm install
```

### Run Development Server
```bash
npm run dev
```

Open [http://localhost:3000](http://localhost:3000) to see the app.

### Build for Production
```bash
npm run build
npm start
```

## Testing with Deployment System

### Step 1: Deploy the Application
1. Push this app to a Git repository
2. Connect the repository to the deployment system
3. Deploy the application

### Step 2: Add Environment Variables
1. Go to the application page in the UI
2. Navigate to "Environment Variables" tab
3. Add the following variables:

**Non-Secret Variables:**
```
PORT=3000
NODE_ENV=production
APP_NAME=EnvTestApp
APP_VERSION=1.0.0
API_URL=https://api.example.com
ENABLE_ANALYTICS=true
ENABLE_DEBUG=false
```

**Secret Variables:**
```
API_KEY=sk_test_1234567890abcdef
DATABASE_URL=postgres://user:password@localhost:5432/testdb
```

### Step 3: Redeploy with Environment Variables
1. Click "Redeploy with Environment Variables" button
2. Wait for deployment to complete

### Step 4: Verify Environment Variables

#### Check Deployment Logs
Look for these log entries:
```
🔍 Fetching environment variables for ECS deployment
  → App ID: abc123
  → Non-secret vars: 6
  → Has secrets: True
  → Secrets ARN: arn:aws:secretsmanager:...

✓ User ID resolved: user123
✓ Loaded 6 non-secret environment variables
  → PORT: 3000
  → NODE_ENV: production
  → APP_NAME: EnvTestApp
  → APP_VERSION: 1.0.0
  → API_URL: https://api.example.com
  → ENABLE_ANALYTICS: true

🔐 Fetching secrets from Secrets Manager...
  → Secrets ARN: arn:aws:secretsmanager:...
  → User ID: user123

✓ Retrieved 2 secrets from Secrets Manager
  → API_KEY: <secret>
  → DATABASE_URL: <secret>
```

#### Check Application Page
1. Open the deployed application URL
2. You should see all environment variables displayed
3. Secrets should be masked (e.g., `***cdef` for API_KEY)

#### Check Server Logs
Look for console output:
```
🔍 Environment Variables Check:
================================
  PORT: 3000
  NODE_ENV: production
  APP_NAME: EnvTestApp
  APP_VERSION: 1.0.0
  API_URL: https://api.example.com
  API_KEY: ***cdef
  DATABASE_URL: postgres://user:***
  ENABLE_ANALYTICS: true
  ENABLE_DEBUG: false
================================
```

## Expected Results

### ✅ Success Indicators
- All environment variables visible on the page
- Secrets are properly masked
- Deployment logs show variable injection
- Server logs show environment variables loaded
- Application runs without errors

### ❌ Failure Indicators
- Variables show "Not set"
- Application crashes on startup
- No environment variable logs in deployment
- Secrets are not accessible

## Troubleshooting

### Variables Not Loading
1. Check deployment logs for environment variable injection
2. Verify variables were added via UI
3. Check that redeployment was triggered
4. Look for error messages in logs

### Secrets Not Accessible
1. Check that secrets were marked as "secret" in UI
2. Verify Secrets Manager ARN in deployment logs
3. Check IAM permissions for Secrets Manager
4. Look for "Could not fetch secrets" errors

### Application Won't Start
1. Check that PORT is set correctly
2. Verify NODE_ENV is set
3. Check for syntax errors in environment variables
4. Review application logs for errors

## What This Tests

This application specifically tests:

1. **Environment Variable Injection**
   - Non-secret variables stored in Firestore
   - Secret variables stored in AWS Secrets Manager
   - Variables injected into ECS task definition

2. **Logging Implementation**
   - Comprehensive logging during deployment
   - Environment variable injection logs
   - Secrets fetching logs
   - Server-side console logs

3. **Security**
   - Secrets are masked in UI
   - Secrets are masked in logs
   - Secrets are accessible in application

4. **Redeployment**
   - Current variables are fetched (not stale data)
   - Variables are re-injected on redeployment
   - Application uses updated variables

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│                    Deployment System                     │
├─────────────────────────────────────────────────────────┤
│                                                          │
│  1. User adds environment variables via UI              │
│     ├─ Non-secrets → Firestore                          │
│     └─ Secrets → AWS Secrets Manager                    │
│                                                          │
│  2. User clicks "Redeploy with Environment Variables"   │
│     ├─ Fetch CURRENT variables from Firestore           │
│     ├─ Fetch secrets from Secrets Manager               │
│     └─ Create deployment with all variables             │
│                                                          │
│  3. Deployment Service injects variables                │
│     ├─ Non-secrets → ECS environment                    │
│     ├─ Secrets → ECS secrets (referenced)               │
│     └─ Log all steps                                    │
│                                                          │
│  4. ECS Task starts with environment variables          │
│     ├─ Loads non-secrets from environment               │
│     ├─ Fetches secrets from Secrets Manager             │
│     └─ Application has access to all variables          │
│                                                          │
└─────────────────────────────────────────────────────────┘
```

## Files

- `app/page.tsx` - Main page displaying environment variables
- `app/layout.tsx` - Root layout
- `app/globals.css` - Global styles
- `app/page.module.css` - Page-specific styles
- `next.config.js` - Next.js configuration
- `package.json` - Dependencies and scripts
- `.env.example` - Example environment variables
- `.env` - Local environment variables (not committed)

## Support

For issues or questions:
1. Check deployment logs for detailed error messages
2. Review DEVELOPER_GUIDE.md in the main repository
3. Verify AWS account configuration
4. Check IAM permissions

## License

MIT
