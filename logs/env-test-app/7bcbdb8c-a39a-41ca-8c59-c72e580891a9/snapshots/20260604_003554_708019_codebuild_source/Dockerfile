FROM public.ecr.aws/docker/library/node:20-alpine AS builder
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM public.ecr.aws/docker/library/node:20-alpine AS runner
WORKDIR /app

ENV NODE_ENV=production
ENV PORT=3000

# Copy standalone output from builder (server.js, node_modules, .next/server, etc.)
COPY --from=builder /app/.next/standalone ./
# Copy static assets (CSS, JS chunks) to the location expected by the standalone server
COPY --from=builder /app/.next/static ./.next/static

# Note: No public/ directory exists in the repository, so we skip that COPY

EXPOSE 3000

CMD ["node", "server.js"]
