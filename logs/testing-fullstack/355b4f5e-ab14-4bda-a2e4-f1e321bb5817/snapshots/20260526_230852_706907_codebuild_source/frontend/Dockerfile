FROM public.ecr.aws/docker/library/node:18-alpine AS builder

# ---------- Builder stage ----------
# Install all dependencies (including dev) so the build can succeed
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci && npm cache clean --force

# Copy the rest of the source code
COPY . .

# Build the Next.js application in standalone mode
# This creates .next/standalone (the server) and .next/static (static assets)
RUN npm run build && \
    test -d .next/standalone && test -d .next/static && \
    # Remove devDependencies – we only need production modules at runtime
    npm prune --production

# ---------- Runtime stage ----------
FROM public.ecr.aws/docker/library/node:18-alpine AS runtime

# Create a non‑root user for security
RUN addgroup -S appgroup && adduser -S appuser -G appgroup
WORKDIR /app

# Copy only the artifacts needed to run the app
COPY --from=builder /app/.next/standalone ./.next/standalone
COPY --from=builder /app/.next/static ./.next/static
COPY --from=builder /app/node_modules ./node_modules
COPY --from=builder /app/package.json ./package.json

# Switch to the non‑root user
USER appuser

# Expose the port that Next.js listens on (binds to 0.0.0.0 by default)
EXPOSE 3000

# Start the Next.js server in standalone mode
CMD ["node", ".next/standalone/server.js"]