FROM public.ecr.aws/docker/library/node:20-alpine AS builder

# Set build-time environment
ENV NODE_ENV=production

WORKDIR /app

# Copy dependency files first for Docker layer caching
COPY package.json package-lock.json ./

# Install all dependencies (including devDependencies needed for build)
RUN npm ci

# Copy the rest of the source code
COPY . .

# Build the Next.js application
RUN npm run build

# -----------------------------------------------------
# Production runner stage
# -----------------------------------------------------
FROM public.ecr.aws/docker/library/node:20-alpine AS runner

ENV NODE_ENV=production
ENV PORT=3000
EXPOSE 3000

WORKDIR /app

# Copy necessary runtime files from builder
# Copy the .next build output
COPY --from=builder /app/.next ./.next

# Copy package.json and package-lock.json for script resolution
COPY --from=builder /app/package.json ./package.json
COPY --from=builder /app/package-lock.json ./package-lock.json

# Copy the production node_modules (only dependencies, not devDependencies)
# This ensures all runtime dependencies (next, react, etc.) are available
RUN npm ci --omit=dev --ignore-scripts --only=production && \
    # Clean npm cache to reduce image size
    npm cache clean --force

# Copy public directory if it exists (created during build)
COPY --from=builder /app/public ./public

# Use the explicit path to the next binary instead of relying on npm start
CMD ["node_modules/.bin/next", "start"]
