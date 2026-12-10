# --- deps ---
FROM node:22-alpine AS deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund

# --- build ---
FROM node:22-alpine AS build
WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1
# Public site address, baked into canonical links / sitemap at build time (.env NEXT_PUBLIC_SITE_URL).
ARG NEXT_PUBLIC_SITE_URL=http://localhost:3000
ENV NEXT_PUBLIC_SITE_URL=$NEXT_PUBLIC_SITE_URL
COPY --from=deps /app/node_modules ./node_modules
COPY . .
RUN npm run build

# --- run (small standalone server) ---
FROM node:22-alpine AS run
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 PORT=3000 HOSTNAME=0.0.0.0
RUN addgroup -S nida && adduser -S nida -G nida
COPY --from=build /app/public ./public
COPY --from=build --chown=nida:nida /app/.next/standalone ./
COPY --from=build --chown=nida:nida /app/.next/static ./.next/static
USER nida
EXPOSE 3000
CMD ["node", "server.js"]
