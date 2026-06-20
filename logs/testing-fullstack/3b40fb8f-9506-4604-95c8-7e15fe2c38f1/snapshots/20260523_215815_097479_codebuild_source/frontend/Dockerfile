FROM public.ecr.aws/docker/library/node:20-alpine AS base

# ---------- Dependencies ----------
FROM base AS deps
WORKDIR /app
COPY package.json package-lock.json* yarn.lock* pnpm-lock.yaml* ./
RUN if [ -f yarn.lock ]; then \
      yarn --frozen-lockfile; \
    elif [ -f package-lock.json ]; then \
      npm ci; \
    elif [ -f pnpm-lock.yaml ]; then \
      corepack enable pnpm && pnpm i --frozen-lockfile; \
    else \
      npm install; \
    fi

# ---------- Build ----------
FROM base AS builder
WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY . .
# Enable Next.js standalone output for a minimal runtime image
RUN echo "const fs = require('fs');\nconst path = require('path');\nconst nextConfigPath = path.join(process.cwd(), 'next.config.js');\nlet config = {};\nif (fs.existsSync(nextConfigPath)) {\n  config = require(nextConfigPath);\n}\nconfig.output = {standalone: true};\nfs.writeFileSync(nextConfigPath, 'module.exports = ' + JSON.stringify(config, null, 2));" > /tmp/enable-standalone.js && node /tmp/enable-standalone.js
RUN npm run build

# Ensure a public directory exists for Next.js static assets
RUN mkdir -p /app/public

# ---------- Runtime ----------
FROM base AS runner
WORKDIR /app
ENV NODE_ENV=production
ENV PORT=3000

# Create non‑root user
RUN addgroup --system --gid 1001 nodejs && \
    adduser --system --uid 1001 --ingroup nodejs nextjs

# Copy built assets
COPY --from=builder /app/public ./public
COPY --from=builder --chown=nextjs:nodejs /app/.next/standalone ./
COPY --from=builder --chown=nextjs:nodejs /app/.next/static ./.next/static

USER nextjs
EXPOSE 3000
CMD ["node", "server.js"]
