FROM public.ecr.aws/docker/library/node:20-alpine AS builder
WORKDIR /app

# Install all dependencies (including dev) – needed for the Next.js build.
COPY package.json package-lock.json* ./
RUN npm ci

# Copy the source code. The repository contains a next.config.js at the root, so this copy is safe.
COPY . ./

# Build the Next.js application. This creates the .next directory and the "public" folder (if any).
RUN npm run build

# Prune dev‑dependencies – only production modules are required at runtime.
RUN npm prune --production

# ---------- Runtime image ----------
FROM public.ecr.aws/docker/library/node:20-alpine AS runtime
WORKDIR /app

# Copy only the artifacts needed to run the app.
COPY --from=builder /app/.next ./.next
COPY --from=builder /app/node_modules ./node_modules
COPY --from=builder /app/package.json ./package.json
COPY --from=builder /app/next.config.js ./next.config.js
# The "public" folder may contain static assets (images, robots.txt, etc.). Copy it if it exists.
COPY --from=builder /app/public ./public

# Use a non‑root user for security (the official Node image provides a "node" user).
USER node

# Runtime configuration – Next.js reads the PORT environment variable.
ENV PORT=3000
EXPOSE 3000

# Start the Next.js production server. Shell form is used so $PORT is expanded at container start.
CMD npx next start -p $PORT