FROM public.ecr.aws/docker/library/node:20-alpine AS builder
# ── Opsynth: env-var build args (auto-generated, do not edit) ──
ARG APP_NAME
ENV APP_NAME=$APP_NAME
# ── End Opsynth block ──
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM public.ecr.aws/docker/library/node:20-alpine
# ── Opsynth: env-var build args (auto-generated, do not edit) ──
ARG APP_NAME
ENV APP_NAME=$APP_NAME
# ── End Opsynth block ──
WORKDIR /app
COPY --from=builder /app/.next/standalone ./
COPY --from=builder /app/.next/static ./.next/static
ENV PORT=3000
EXPOSE 3000
CMD ["node", "server.js"]
