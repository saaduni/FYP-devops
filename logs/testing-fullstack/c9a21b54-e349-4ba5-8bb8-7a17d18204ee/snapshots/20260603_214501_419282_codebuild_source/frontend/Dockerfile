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

# Copy only production dependencies to keep image small
COPY package.json package-lock.json ./
RUN npm ci --production

# Copy built output from builder
COPY --from=builder /app/.next ./.next
# Copy runtime configuration files (next.config.js reads at startup, .env may be needed)
COPY --from=builder /app/next.config.js ./
COPY --from=builder /app/.env ./

EXPOSE 3000
# Use the next CLI from production node_modules to start the server
CMD ["node_modules/.bin/next", "start"]
