/**
 * Firebase client configuration.
 *
 * This keeps client-only Firebase SDK setup in one place and avoids
 * importing firebase/app directly from UI components.
 */

'use client';

import { getApp, getApps, initializeApp, type FirebaseApp } from 'firebase/app';
import { getAnalytics, isSupported, type Analytics } from 'firebase/analytics';

export type FirebaseClientConfig = {
  apiKey: string;
  authDomain: string;
  projectId: string;
  storageBucket: string;
  messagingSenderId: string;
  appId: string;
  measurementId?: string;
};

const firebaseConfig: FirebaseClientConfig = {
  apiKey: process.env.NEXT_PUBLIC_FIREBASE_API_KEY || '',
  authDomain: process.env.NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN || '',
  projectId: process.env.NEXT_PUBLIC_FIREBASE_PROJECT_ID || '',
  storageBucket: process.env.NEXT_PUBLIC_FIREBASE_STORAGE_BUCKET || '',
  messagingSenderId: process.env.NEXT_PUBLIC_FIREBASE_MESSAGING_SENDER_ID || '',
  appId: process.env.NEXT_PUBLIC_FIREBASE_APP_ID || '',
  measurementId: process.env.NEXT_PUBLIC_FIREBASE_MEASUREMENT_ID || undefined,
};

const isFirebaseConfigured = Object.entries(firebaseConfig).every(([key, value]) => {
  if (key === 'measurementId') {
    return true;
  }
  return typeof value === 'string' && value.length > 0;
});

export const firebaseApp: FirebaseApp | null = isFirebaseConfigured
  ? getApps().length > 0
    ? getApp()
    : initializeApp(firebaseConfig)
  : null;

let analyticsPromise: Promise<Analytics | null> | null = null;

export async function getFirebaseAnalytics(): Promise<Analytics | null> {
  if (!firebaseApp || typeof window === 'undefined' || !firebaseConfig.measurementId) {
    return null;
  }

  if (!analyticsPromise) {
    analyticsPromise = (async () => {
      if (!(await isSupported())) {
        return null;
      }
      return getAnalytics(firebaseApp);
    })();
  }

  return analyticsPromise;
}

export function getFirebaseConfig(): FirebaseClientConfig {
  return firebaseConfig;
}
