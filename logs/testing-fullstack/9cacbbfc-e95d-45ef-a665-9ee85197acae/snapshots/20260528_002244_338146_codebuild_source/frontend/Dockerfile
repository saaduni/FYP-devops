## ---------- Build Stage ----------
FROM public.ecr.aws/docker/library/node:20-alpine AS builder
WORKDIR /app

# Install all dependencies (including dev dependencies needed for the build)
COPY package.json package-lock.json* ./
RUN npm ci

# Copy source code and build the Next.js application in standalone mode
COPY . .
RUN npm run build

## ---------- Runtime Stage ----------
FROM public.ecr.aws/docker/library/node:20-alpine
WORKDIR /app

# Copy the optimized standalone build produced by Next.js
#   - .next/standalone contains server.js and the minimal runtime files
#   - .next/static contains static assets that must be served
COPY --from=builder /app/.next/standalone ./
COPY --from=builder /app/.next/static ./.next/static

# The application reads PORT from the environment and binds to 0.0.0.0.
ENV PORT=3000
EXPOSE 3000

# Start the Next.js server. The standalone build provides a ready‑to‑run server.js at the workdir root.
CMD ["node", "server.js"]