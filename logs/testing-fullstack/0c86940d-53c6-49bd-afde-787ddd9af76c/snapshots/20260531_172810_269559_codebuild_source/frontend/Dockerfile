FROM public.ecr.aws/docker/library/node:20-alpine AS base

# Stage 1: Install production dependencies (no devDependencies)
FROM base AS deps
WORKDIR /app
COPY package.json package-lock.json* ./
RUN npm ci --only=production

# Stage 2: Build the application (full install + build)
FROM base AS builder
WORKDIR /app
COPY package.json package-lock.json* ./
RUN npm ci
COPY . .
RUN npm run build

# Stage 3: Production runtime
FROM base AS runner
WORKDIR /app

ENV NODE_ENV=production
ENV PORT=3000
ENV HOSTNAME="0.0.0.0"

# Create a non-root user with fixed UID/GID
RUN addgroup --system --gid 1001 nodejs && \
    adduser --system --uid 1001 nextjs

# Copy production node_modules from deps stage
COPY --from=deps /app/node_modules ./node_modules

# Copy built .next folder from builder stage
COPY --from=builder /app/.next ./.next

# Copy runtime configuration files (next.config.js is needed at runtime)
COPY package.json next.config.js ./

# Ensure .next directory exists and set ownership for non-root user (for cache writes)
RUN mkdir -p .next && chown -R nextjs:nodejs .next

USER nextjs

EXPOSE 3000

CMD ["node_modules/.bin/next", "start"]
