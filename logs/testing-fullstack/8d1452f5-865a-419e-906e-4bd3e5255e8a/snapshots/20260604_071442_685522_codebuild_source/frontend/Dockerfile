FROM public.ecr.aws/docker/library/node:20-alpine AS builder
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM public.ecr.aws/docker/library/node:20-alpine
WORKDIR /app
ENV NODE_ENV=production

# Copy package files and config
COPY --from=builder /app/package.json /app/package-lock.json ./
COPY --from=builder /app/next.config.js ./

# Copy built output and dependencies
COPY --from=builder /app/.next ./.next

# No public/ directory in repository – omitted

EXPOSE 3000
CMD ["npm", "run", "start"]