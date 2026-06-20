'use client';

import React, { useState, useRef } from 'react';
import { useAuth } from '@/contexts/AuthContext';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Button } from '@/components/ui/button';
import { updateProfile, uploadAvatar, changePassword } from '@/lib/actions/settings';
import { User, Camera, Lock, Check, AlertCircle } from 'lucide-react';

/**
 * Profile Settings Page
 * Allows users to edit personal info, upload avatar, and change password
 * Requirements: 11.1, 11.2
 */
export default function ProfileSettingsPage() {
  const { user, refreshUser } = useAuth();
  const [profileLoading, setProfileLoading] = useState(false);
  const [profileSuccess, setProfileSuccess] = useState(false);
  const [profileError, setProfileError] = useState<string | null>(null);

  const [avatarLoading, setAvatarLoading] = useState(false);
  const [avatarError, setAvatarError] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const [passwordLoading, setPasswordLoading] = useState(false);
  const [passwordSuccess, setPasswordSuccess] = useState(false);
  const [passwordError, setPasswordError] = useState<string | null>(null);

  /**
   * Handle profile form submission
   */
  const handleProfileSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setProfileLoading(true);
    setProfileError(null);
    setProfileSuccess(false);

    const formData = new FormData(e.currentTarget);
    const result = await updateProfile(formData);

    setProfileLoading(false);
    if (result.success) {
      setProfileSuccess(true);
      await refreshUser();
      setTimeout(() => setProfileSuccess(false), 3000);
    } else {
      setProfileError(result.error || 'Failed to update profile');
    }
  };

  /**
   * Handle avatar file selection
   */
  const handleAvatarChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    setAvatarLoading(true);
    setAvatarError(null);

    const formData = new FormData();
    formData.append('avatar', file);

    const result = await uploadAvatar(formData);

    setAvatarLoading(false);
    if (result.success) {
      await refreshUser();
    } else {
      setAvatarError(result.error || 'Failed to upload avatar');
    }

    // Reset file input
    if (fileInputRef.current) {
      fileInputRef.current.value = '';
    }
  };

  /**
   * Handle password change form submission
   */
  const handlePasswordSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setPasswordLoading(true);
    setPasswordError(null);
    setPasswordSuccess(false);

    const formData = new FormData(e.currentTarget);
    const result = await changePassword(formData);

    setPasswordLoading(false);
    if (result.success) {
      setPasswordSuccess(true);
      // Reset form
      e.currentTarget.reset();
      setTimeout(() => setPasswordSuccess(false), 3000);
    } else {
      setPasswordError(result.error || 'Failed to change password');
    }
  };

  if (!user) {
    return (
      <div className="flex items-center justify-center py-12">
        <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-[var(--text-primary)]" />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Avatar Section */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Camera className="h-5 w-5" />
            Profile Picture
          </CardTitle>
          <CardDescription>
            Upload a profile picture to personalize your account
          </CardDescription>
        </CardHeader>
        <CardContent>
          <div className="flex items-center gap-6">
            {/* Avatar Preview */}
            <div className="relative">
              <div className="h-24 w-24 rounded-full bg-[var(--background-tertiary)] flex items-center justify-center overflow-hidden border-2 border-[var(--border-default)]">
                {user.avatarUrl ? (
                  <img
                    src={user.avatarUrl}
                    alt={user.fullName || user.username}
                    className="h-full w-full object-cover"
                  />
                ) : (
                  <User className="h-12 w-12 text-[var(--text-tertiary)]" />
                )}
              </div>
              {avatarLoading && (
                <div className="absolute inset-0 flex items-center justify-center bg-black/50 rounded-full">
                  <div className="animate-spin rounded-full h-6 w-6 border-b-2 border-white" />
                </div>
              )}
            </div>

            {/* Upload Button */}
            <div className="flex flex-col gap-2">
              <input
                ref={fileInputRef}
                type="file"
                accept="image/jpeg,image/png,image/gif,image/webp"
                onChange={handleAvatarChange}
                className="hidden"
                id="avatar-upload"
                aria-label="Upload avatar"
              />
              <Button
                variant="secondary"
                size="sm"
                onClick={() => fileInputRef.current?.click()}
                disabled={avatarLoading}
              >
                {avatarLoading ? 'Uploading...' : 'Upload new picture'}
              </Button>
              <p className="text-xs text-[var(--text-tertiary)]">
                JPEG, PNG, GIF, or WebP. Max 5MB.
              </p>
              {avatarError && (
                <p className="text-xs text-[var(--status-error)] flex items-center gap-1">
                  <AlertCircle className="h-3 w-3" />
                  {avatarError}
                </p>
              )}
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Personal Information Section */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <User className="h-5 w-5" />
            Personal Information
          </CardTitle>
          <CardDescription>
            Update your personal details and contact information
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleProfileSubmit} className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <Input
                label="Username"
                name="username"
                defaultValue={user.username}
                disabled
                className="opacity-60"
              />
              <Input
                label="Email"
                name="email"
                type="email"
                defaultValue={user.email}
                disabled
                className="opacity-60"
              />
            </div>

            <Input
              label="Full Name"
              name="fullName"
              defaultValue={user.fullName || ''}
              placeholder="Enter your full name"
            />

            <div className="grid gap-4 sm:grid-cols-2">
              <Input
                label="Phone"
                name="phone"
                type="tel"
                placeholder="Enter your phone number"
              />
              <Input
                label="Company"
                name="company"
                placeholder="Enter your company name"
              />
            </div>

            <div className="grid gap-4 sm:grid-cols-2">
              <Input
                label="Job Title"
                name="jobTitle"
                placeholder="Enter your job title"
              />
              <Input
                label="Location"
                name="location"
                placeholder="Enter your location"
              />
            </div>

            {profileError && (
              <div className="flex items-center gap-2 text-sm text-[var(--status-error)]">
                <AlertCircle className="h-4 w-4" />
                {profileError}
              </div>
            )}

            {profileSuccess && (
              <div className="flex items-center gap-2 text-sm text-[var(--status-success)]">
                <Check className="h-4 w-4" />
                Profile updated successfully
              </div>
            )}

            <div className="flex justify-end">
              <Button type="submit" loading={profileLoading}>
                Save Changes
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {/* Password Change Section */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Lock className="h-5 w-5" />
            Change Password
          </CardTitle>
          <CardDescription>
            Update your password to keep your account secure
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handlePasswordSubmit} className="space-y-4">
            <Input
              label="Current Password"
              name="currentPassword"
              type="password"
              placeholder="Enter your current password"
              required
            />

            <Input
              label="New Password"
              name="newPassword"
              type="password"
              placeholder="Enter your new password"
              required
            />

            <Input
              label="Confirm New Password"
              name="confirmPassword"
              type="password"
              placeholder="Confirm your new password"
              required
            />

            <p className="text-xs text-[var(--text-tertiary)]">
              Password must be at least 8 characters long.
            </p>

            {passwordError && (
              <div className="flex items-center gap-2 text-sm text-[var(--status-error)]">
                <AlertCircle className="h-4 w-4" />
                {passwordError}
              </div>
            )}

            {passwordSuccess && (
              <div className="flex items-center gap-2 text-sm text-[var(--status-success)]">
                <Check className="h-4 w-4" />
                Password changed successfully
              </div>
            )}

            <div className="flex justify-end">
              <Button type="submit" loading={passwordLoading}>
                Change Password
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
