FROM public.ecr.aws/docker/library/node:20-alpine AS builder
WORKDIR /app

# Install dependencies (cached layer)
COPY package.json package-lock.json ./
RUN npm ci

# Copy source and build
COPY . .
RUN npm run build

# ---------- Runner Stage ----------
FROM public.ecr.aws/docker/library/node:20-alpine AS runner
WORKDIR /app

ENV NODE_ENV=production
ENV PORT=3000

# Install production dependencies only
COPY package.json package-lock.json ./
RUN npm ci --only=production

# Copy built artifacts and runtime configuration
COPY --from=builder /app/.next ./.next
COPY --from=builder /app/next.config.js ./
COPY --from=builder /app/package.json ./

# No public/ directory exists in the repository – do NOT add a COPY for it

EXPOSE 3000

CMD ["./node_modules/.bin/next", "start"]
