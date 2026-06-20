import styles from './page.module.css'

export default function Home() {
  // Server-side environment variables
  const serverEnvVars = {
    PORT: process.env.PORT || 'Not set',
    NODE_ENV: (process.env.NODE_ENV as string) || 'Not set',
    APP_NAME: process.env.APP_NAME || 'Not set',
    APP_VERSION: process.env.APP_VERSION || 'Not set',
    API_URL: process.env.API_URL || 'Not set',
    API_KEY: process.env.API_KEY ? '***' + process.env.API_KEY.slice(-4) : 'Not set',
    DATABASE_URL: process.env.DATABASE_URL ? process.env.DATABASE_URL.split('@')[0] + '@***' : 'Not set',
    ENABLE_ANALYTICS: process.env.ENABLE_ANALYTICS || 'Not set',
    ENABLE_DEBUG: process.env.ENABLE_DEBUG || 'Not set',
  }

  // Log environment variables on server (will appear in deployment logs)
  console.log('🔍 Environment Variables Check:')
  console.log('================================')
  Object.entries(serverEnvVars).forEach(([key, value]) => {
    console.log(`  ${key}: ${value}`)
  })
  console.log('================================')

  return (
    <main className={styles.main}>
      <div className={styles.container}>
        <div className={styles.header}>
          <h1 className={styles.title}>🔐 Environment Variables Test</h1>
          <p className={styles.subtitle}>
            Testing environment variables implementation and logging
          </p>
        </div>

        <div className={styles.card}>
          <h2 className={styles.cardTitle}>✅ Server-Side Environment Variables</h2>
          <p className={styles.cardDescription}>
            These variables are loaded on the server and should be visible in deployment logs
          </p>
          
          <div className={styles.envList}>
            {Object.entries(serverEnvVars).map(([key, value]) => (
              <div key={key} className={styles.envItem}>
                <span className={styles.envKey}>{key}</span>
                <span className={styles.envValue}>{value}</span>
              </div>
            ))}
          </div>
        </div>

        <div className={styles.infoCard}>
          <h3 className={styles.infoTitle}>📋 How to Test</h3>
          <ol className={styles.infoList}>
            <li>Deploy this application using the deployment system</li>
            <li>Add environment variables via the UI</li>
            <li>Click "Redeploy with Environment Variables"</li>
            <li>Check the deployment logs for environment variable injection</li>
            <li>Visit this page to see the variables in action</li>
            <li>Check server logs for the console output above</li>
          </ol>
        </div>

        <div className={styles.statusCard}>
          <div className={styles.statusItem}>
            <span className={styles.statusLabel}>Status:</span>
            <span className={styles.statusValue}>
              {serverEnvVars.NODE_ENV !== 'Not set' ? '✅ Running' : '❌ Not Configured'}
            </span>
          </div>
          <div className={styles.statusItem}>
            <span className={styles.statusLabel}>Environment:</span>
            <span className={styles.statusValue}>{serverEnvVars.NODE_ENV}</span>
          </div>
          <div className={styles.statusItem}>
            <span className={styles.statusLabel}>Port:</span>
            <span className={styles.statusValue}>{serverEnvVars.PORT}</span>
          </div>
        </div>

        <div className={styles.footer}>
          <p>Check your deployment logs to see the environment variables being loaded!</p>
        </div>
      </div>
    </main>
  )
}
