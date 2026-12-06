# Stage 1: Base
FROM node:22-alpine AS base
WORKDIR /app

# Stage 2: Builder
FROM base AS builder
COPY package*.json ./
RUN npm ci || npm install
COPY . .
RUN sed -i 's/RENDER_API_URL_PLACEHOLDER/http:\/\/localhost:8000/g' src/environments/environment.prod.ts
RUN sed -i 's/RENDER_WS_URL_PLACEHOLDER/ws:\/\/localhost:8000/g' src/environments/environment.prod.ts
RUN npm run build -- --configuration production

# Stage 3: Production (non-root unprivileged nginx)
FROM nginxinc/nginx-unprivileged:alpine AS production
COPY --from=builder /app/dist/admin-dashboard/browser /usr/share/nginx/html
RUN sed -i 's/listen       8080;/listen       4200;/g' /etc/nginx/conf.d/default.conf

EXPOSE 4200

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD wget -q -O /dev/null http://127.0.0.1:4200/ || exit 1

CMD ["nginx", "-g", "daemon off;"]
