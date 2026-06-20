FROM public.ecr.aws/docker/library/node:20-alpine
WORKDIR /app
COPY . .
ENV NODE_ENV=production
ENV PORT=3000
EXPOSE 3000
CMD ["node", "node_modules/.bin/next", "start"]
