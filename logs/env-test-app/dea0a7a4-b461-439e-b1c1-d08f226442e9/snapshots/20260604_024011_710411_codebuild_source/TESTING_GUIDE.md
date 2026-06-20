# Testing Guide: Environment Variables Implementation

This guide walks you through testing the environment variables implementation using this test app.

## Quick Start

### 1. Install Dependencies

```bash
cd repo-for-testing/env-test-app
npm install
```

### 2. Test Locally

```bash
# Run development server
npm run dev

# Open http://localhost:3000
# You should see all environment variables from .env file
```

### 3. Test Production Build

```bash
# Build the application
npm run build

# Start production server
npm start

# Open http://localhost:3000
# Verify environment variables are loaded
```

## Deployment Testing

### Step 1: Prepare Repository

```bash
# Initialize git repository (if not already)
cd repo-for-testing/env-test-app
git init
git add .
git commit -m "Initial commit: Environment variables test app"

# Push to your Git hosting service (GitHub, GitLab, etc.)
git remote add origin <your-repo-url>
git push -u origin main
```

### Step 2: Deploy via Deployment System

1. **Connect Repository**
   - Open the deployment system UI
   - Click "New Application"
   - Connect your Git repository
   - Select the `env-test-app` directory

2. **Initial Deployment**
   - Click "Deploy"
   - Wait for deployment to complete
   - Note the deployment URL

3. **Verify Initial Deployment**
   - Open the deployment URL
   - You should see "Not set" for most variables
   - This is expected - we haven't added variables yet

### Step 3: Add Environment Variables

1. **Navigate to Environment Variables**
   - Go to your application page
   - Click "Environment Variables" tab

2. **Add Non-Secret Variables**
   ```
   PORT = 3000
   NODE_ENV = production
   APP_NAME = EnvTestApp
   APP_VERSION = 1.0.0
   API_URL = https://api.example.com
   ENABLE_ANALYTICS = true
   ENABLE_DEBUG = false
   ```
   - Mark as "Non-Secret"

3. **Add Secret Variables**
   ```
   API_KEY = sk_test_1234567890abcdef
   DATABASE_URL = postgres://user:password@localhost:5432/testdb
   ```
   - Mark as "Secret"

4. **Save Variables**
   - Click "Save"
   - Verify success message

### Step 4: Verify Variables Saved

1. **Refresh the Page**
   - Variables should still be visible
   - Secrets should be masked (e.g., `sk****cdef`)

2. **Check Backend Logs**
   - Look for "Environment variables updated" message
   - Verify variables count is correct

### Step 5: Redeploy with Environment Variables

1. **Trigger Redeployment**
   - Click "Redeploy with Environment Variables" button
   - Wait for deployment to start

2. **Monitor Deployment Logs**
   - Watch for these log entries:
   
   ```
   🔄 Redeploying with CURRENT environment variables
     → Non-secret vars: 7
     → Has secrets: True
   
   🔍 Fetching environment variables for ECS deployment
     → App ID: abc123
     → Non-secret vars: 7
     → Has secrets: True
     → Secrets ARN: arn:aws:secretsmanager:...
   
   ✓ User ID resolved: user123
   ✓ Loaded 7 non-secret environment variables
     → PORT: 3000
     → NODE_ENV: production
     → APP_NAME: EnvTestApp
     → APP_VERSION: 1.0.0
     → API_URL: https://api.example.com
     → ENABLE_ANALYTICS: true
     → ENABLE_DEBUG: false
   
   🔐 Fetching secrets from Secrets Manager...
     → Secrets ARN: arn:aws:secretsmanager:...
     → User ID: user123
   
   ✓ Retrieved 2 secrets from Secrets Manager
     → API_KEY: <secret>
     → DATABASE_URL: <secret>
   ```

3. **Wait for Deployment to Complete**
   - Should take 5-10 minutes
   - Watch for "Deployment completed successfully" message

### Step 6: Verify Deployed Application

1. **Open Deployment URL**
   - Navigate to the deployed application
   - You should see all environment variables displayed

2. **Check Variable Values**
   - ✅ PORT: 3000
   - ✅ NODE_ENV: production
   - ✅ APP_NAME: EnvTestApp
   - ✅ APP_VERSION: 1.0.0
   - ✅ API_URL: https://api.example.com
   - ✅ API_KEY: ***cdef (masked)
   - ✅ DATABASE_URL: postgres://user:*** (masked)
   - ✅ ENABLE_ANALYTICS: true
   - ✅ ENABLE_DEBUG: false

3. **Check Status Section**
   - Status: ✅ Running
   - Environment: production
   - Port: 3000

### Step 7: Verify Server Logs

1. **Access Container Logs**
   - Go to deployment details page
   - Click "Logs" tab

2. **Look for Console Output**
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

## Testing Scenarios

### Scenario 1: Update Environment Variable

1. Change a variable value (e.g., APP_VERSION = 2.0.0)
2. Save changes
3. Redeploy with environment variables
4. Verify new value appears in deployed app

**Expected Result:** ✅ Application shows updated value

### Scenario 2: Add New Variable

1. Add a new variable (e.g., NEW_FEATURE = enabled)
2. Save changes
3. Redeploy with environment variables
4. Verify new variable appears in deployed app

**Expected Result:** ✅ New variable is visible

### Scenario 3: Remove Variable

1. Remove a variable
2. Save changes
3. Redeploy with environment variables
4. Verify variable shows "Not set" in deployed app

**Expected Result:** ✅ Variable is removed

### Scenario 4: Convert to Secret

1. Change a non-secret variable to secret
2. Save changes
3. Redeploy with environment variables
4. Verify variable is masked in UI and app

**Expected Result:** ✅ Variable is now masked

### Scenario 5: Secrets Manager Failure

1. Temporarily break AWS credentials
2. Try to fetch environment variables
3. Verify partial data is returned

**Expected Result:** ✅ Non-secrets still load, error message shown

## Verification Checklist

### Deployment Logs
- [ ] See "Redeploying with CURRENT environment variables"
- [ ] See "Fetching environment variables for ECS deployment"
- [ ] See "User ID resolved"
- [ ] See "Loaded X non-secret environment variables"
- [ ] See each variable listed
- [ ] See "Fetching secrets from Secrets Manager"
- [ ] See "Retrieved X secrets"
- [ ] See emoji indicators (🔍 ✓ ✗ 🔐)

### Application Page
- [ ] All variables are displayed
- [ ] Secrets are masked
- [ ] Status shows "Running"
- [ ] Environment shows "production"
- [ ] Port shows correct value

### Server Logs
- [ ] Console output shows environment variables
- [ ] Variables are logged on each request
- [ ] Secrets are masked in logs

### API Responses
- [ ] GET /env-vars returns all variables
- [ ] Secrets are masked in response
- [ ] secrets_error field is present
- [ ] PUT /env-vars saves successfully
- [ ] POST /redeploy-with-env triggers deployment

## Troubleshooting

### Issue: Variables Show "Not set"

**Possible Causes:**
- Variables not added via UI
- Redeployment not triggered
- Environment variables not injected

**Solution:**
1. Check deployment logs for variable injection
2. Verify variables were saved
3. Trigger redeployment
4. Check for error messages

### Issue: Secrets Not Loading

**Possible Causes:**
- AWS account not configured
- IAM permissions missing
- Secrets Manager ARN invalid

**Solution:**
1. Check backend logs for specific error
2. Verify AWS account is connected
3. Check IAM role has secretsmanager:GetSecretValue
4. Verify secrets ARN in Firestore

### Issue: Deployment Fails

**Possible Causes:**
- Invalid environment variable values
- Missing required variables
- Build errors

**Solution:**
1. Check deployment logs for errors
2. Verify all required variables are set
3. Check for syntax errors in values
4. Review build logs

### Issue: Logs Not Visible

**Possible Causes:**
- Container not started yet
- Log group doesn't exist
- AWS account ID missing

**Solution:**
1. Wait a few moments and refresh
2. Check for retry messages
3. Verify deployment record has aws_account_id
4. Check CloudWatch log group exists

## Success Criteria

### ✅ All Tests Pass When:

1. **Variables Save Correctly**
   - Can add variables via UI
   - Variables persist after refresh
   - Secrets are masked

2. **Redeployment Works**
   - Triggers successfully
   - Uses current variables
   - Logs show injection

3. **Application Works**
   - All variables visible
   - Secrets are masked
   - Application runs without errors

4. **Logging Works**
   - Deployment logs show injection
   - Server logs show variables
   - Emoji indicators present

5. **Error Handling Works**
   - Partial data on secrets failure
   - Clear error messages
   - Application still works

## Next Steps

After successful testing:

1. **Document Results**
   - Take screenshots
   - Save log outputs
   - Note any issues

2. **Test Edge Cases**
   - Very long variable values
   - Special characters
   - Many variables (50+)

3. **Performance Testing**
   - Measure deployment time
   - Check log fetching speed
   - Monitor resource usage

4. **Production Deployment**
   - Deploy to production
   - Monitor for issues
   - Gather user feedback

## Support

For issues:
1. Check DEVELOPER_GUIDE.md
2. Review backend logs
3. Verify AWS configuration
4. Contact support with deployment ID
