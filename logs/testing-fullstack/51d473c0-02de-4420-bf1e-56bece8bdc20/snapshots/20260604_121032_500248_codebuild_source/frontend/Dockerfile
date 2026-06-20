FROM public.ecr.aws/docker/library/node:20-alpine

WORKDIR /app

# Copy all pre-built files including node_modules and .next
COPY . .

# Set environment variables
ENV PORT=3000
ENV NODE_ENV=production

# Expose the application port
EXPOSE 3000

# Start the Next.js application
CMD ["npm", "start"]
