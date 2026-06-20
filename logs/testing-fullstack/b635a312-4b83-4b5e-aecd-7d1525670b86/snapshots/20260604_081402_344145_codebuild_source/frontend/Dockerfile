# .dockerignore should include: node_modules, .next, .env.local, .git, *.md, etc.

FROM public.ecr.aws/docker/library/node:20-alpine AS builder
WORKDIR /app

# Copy dependency manifests and install all dependencies (including devDependencies for build)
COPY package.json package-lock.json ./
RUN npm ci --frozen-lockfile

# Copy the rest of the source code
COPY . .

# Build the Next.js application
RUN npm run build

# Production stage
FROM public.ecr.aws/docker/library/node:20-alpine
WORKDIR /app

# Copy only what is needed for production runtime
COPY --from=builder /app/package.json /app/package-lock.json ./
COPY --from=builder /app/next.config.js ./
COPY --from=builder /app/.env ./
COPY --from=builder /app/.next ./.next

# Install only production dependencies
RUN npm ci --only=production --frozen-lockfile

# Set environment variable for port
ENV PORT=3000
EXPOSE 3000

# Start the Next.js server
CMD ["node_modules/.bin/next", "start"]
