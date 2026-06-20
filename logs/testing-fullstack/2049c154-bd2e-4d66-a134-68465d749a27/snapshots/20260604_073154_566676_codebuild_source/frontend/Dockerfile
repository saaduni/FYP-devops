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
ENV HOST=0.0.0.0

# Copy production dependencies first for better caching
COPY package.json package-lock.json ./
RUN npm ci --only=production --ignore-scripts

# Copy build output and necessary config files
COPY --from=builder /app/.next ./.next
COPY next.config.js ./

EXPOSE 3000

# Run as non-root user for security
USER node

CMD ["npm", "run", "start"]