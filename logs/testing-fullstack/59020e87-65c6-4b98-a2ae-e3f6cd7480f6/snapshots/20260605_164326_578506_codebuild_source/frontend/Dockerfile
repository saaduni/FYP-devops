FROM public.ecr.aws/docker/library/node:20-alpine
# ── Opsynth: env-var build args (auto-generated, do not edit) ──
ARG NEXT_PUBLIC_API_URL
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL
# ── End Opsynth block ──
WORKDIR /app

# Copy all pre-built files (node_modules, .next, etc. are already present)
COPY . .

# Set environment variable for port
ENV PORT=3000
EXPOSE 3000

# Start the Next.js application
CMD ["npm", "start"]
