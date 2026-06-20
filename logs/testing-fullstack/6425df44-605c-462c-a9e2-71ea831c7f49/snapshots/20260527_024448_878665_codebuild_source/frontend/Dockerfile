# ---------- Builder stage ----------
FROM public.ecr.aws/docker/library/node:18-alpine AS builder
WORKDIR /app

# Install all dependencies (including dev) needed for the build
COPY package.json package-lock.json ./
RUN npm ci

# Copy source files
COPY . .

# Build Next.js in standalone mode (requires next.config.js with output: 'standalone')
RUN npm run build

# Remove dev‑only packages – keep only production deps for the runtime image
RUN npm prune --production

# ---------- Runtime stage ----------
FROM public.ecr.aws/docker/library/node:18-alpine AS runtime
WORKDIR /app

# Copy the compiled standalone server
COPY --from=builder /app/.next/standalone .
# Copy static assets required at runtime
COPY --from=builder /app/.next/static ./static
# Copy public assets (if any)
COPY --from=builder /app/public ./public
# Copy the trimmed production node_modules
COPY --from=builder /app/node_modules ./node_modules
# Copy package.json for metadata (optional but useful)
COPY --from=builder /app/package.json ./package.json

# Environment configuration
ENV PORT=3000
EXPOSE 3000

# The standalone build includes a server.js entry point
CMD ["node", "server.js"]