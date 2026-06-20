# Stage 1: Build
FROM public.ecr.aws/docker/library/node:20-alpine AS builder
WORKDIR /app

# Copy dependency files first for better layer caching
COPY package.json package-lock.json ./
RUN npm ci

# Copy all source files
COPY . .

# Build the Next.js application
RUN npm run build

# Stage 2: Production
FROM public.ecr.aws/docker/library/node:20-alpine
WORKDIR /app

# Copy production dependencies only
COPY --from=builder /app/package.json /app/package-lock.json ./

# Copy the built Next.js output (.next directory)
COPY --from=builder /app/.next ./.next

# Copy static assets (public directory) - verified present in repo_manifest
COPY --from=builder /app/public ./public

# Copy next.config.js for runtime configuration
COPY --from=builder /app/next.config.js ./

# Set environment variables
ENV NODE_ENV=production
ENV PORT=3000

# Expose the application port
EXPOSE 3000

# Start the Next.js application
CMD ["npm", "run", "start"]