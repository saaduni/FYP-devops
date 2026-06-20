FROM public.ecr.aws/docker/library/node:20-alpine AS builder
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --frozen-lockfile
COPY . .
RUN npm run build

FROM public.ecr.aws/docker/library/node:20-alpine
RUN apk --no-cache add ca-certificates
WORKDIR /app

# Copy standalone server and its dependencies
COPY --from=builder /app/.next/standalone ./

# Copy static assets (needed for standalone mode)
COPY --from=builder /app/.next/static ./.next/static

ENV PORT=3000
EXPOSE 3000

CMD ["node", "server.js"]
