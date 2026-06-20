FROM public.ecr.aws/docker/library/node:20-alpine
# ── Opsynth: env-var build args (auto-generated, do not edit) ──
ARG NEXT_PUBLIC_API_URL
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL
# ── End Opsynth block ──
WORKDIR /app
COPY . .
ENV NODE_ENV=production
ENV PORT=3000
EXPOSE 3000
CMD ["node", "node_modules/.bin/next", "start"]
