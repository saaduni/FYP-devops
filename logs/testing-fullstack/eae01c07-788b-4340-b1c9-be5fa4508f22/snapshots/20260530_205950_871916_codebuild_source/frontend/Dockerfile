FROM public.ecr.aws/docker/library/node:20-alpine AS builder
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM public.ecr.aws/docker/library/node:20-alpine
WORKDIR /app
ENV NODE_ENV=production
ENV PORT=3000
EXPOSE 3000
COPY package.json package-lock.json next.config.js ./
RUN npm ci --only=production && npm cache clean --force
COPY --from=builder /app/.next ./.next
CMD ["npm", "run", "start"]
