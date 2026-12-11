# ─── Stage 1: Node.js builder ────────────────────────────────────────────────
FROM node:20-alpine AS builder

WORKDIR /app

# Install dependencies
COPY package*.json ./
RUN npm ci --frozen-lockfile

# Copy source and build
COPY . .

# Build args for VITE — only VITE_ prefixed vars are exposed to the browser
ARG VITE_API_BASE_URL=http://localhost:8000
ARG VITE_SSE_BASE_URL=http://localhost:8000

ENV VITE_API_BASE_URL=$VITE_API_BASE_URL
ENV VITE_SSE_BASE_URL=$VITE_SSE_BASE_URL

RUN npm run build


# ─── Stage 2: Nginx serving static files ────────────────────────────────────
FROM nginx:1.25-alpine AS runtime

# Remove default config
RUN rm /etc/nginx/conf.d/default.conf

# Copy built assets
COPY --from=builder /app/dist /usr/share/nginx/html

# Copy our nginx config (Nginx in the frontend container handles SPA routing)
COPY nginx-spa.conf /etc/nginx/conf.d/default.conf

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]
