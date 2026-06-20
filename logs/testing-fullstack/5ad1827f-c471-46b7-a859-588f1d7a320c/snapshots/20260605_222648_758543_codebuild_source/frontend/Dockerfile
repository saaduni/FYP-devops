FROM public.ecr.aws/docker/library/node:20-alpine AS builder
WORKDIR /app

# Copy dependency files first for layer caching
COPY package.json package-lock.json ./
RUN npm ci

# Copy the rest of the source code
COPY . .

# Build the Next.js application
RUN npm run build

# Production stage
FROM public.ecr.aws/docker/library/node:20-alpine
WORKDIR /app

# Set environment variables
ENV PORT=3000
ENV NODE_ENV=production
EXPOSE 3000

# Copy production dependencies
COPY --from=builder /app/package.json /app/package-lock.json ./
RUN npm ci --production --ignore-scripts

# Copy Next.js build output and configuration
COPY --from=builder /app/.next ./.next
COPY --from=builder /app/public ./public
COPY --from=builder /app/next.config.js ./
COPY --from=builder /app/package.json ./

# Use non-root user for security
RUN addgroup --system --gid 1001 nodejs && \
    adduser --system --uid 1001 nextjs && \
    chown -R nextjs:nodejs /app
USER nextjs

# Start the Next.js application
CMD ["./node_modules/.bin/next", "start"]
