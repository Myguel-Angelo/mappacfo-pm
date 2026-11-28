# Build de produção do frontend. Em produção a etapa "web" (nginx) serve o dist/ atrás do Traefik.
# Para extrair localmente: docker build --target dist --output type=local,dest=dist .

FROM node:24-slim AS deps
WORKDIR /app
ENV COREPACK_ENABLE_DOWNLOAD_PROMPT=0
RUN corepack enable
COPY package.json pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile

FROM deps AS build
COPY . .
RUN pnpm build

# Só os arquivos estáticos, sem node nem node_modules.
FROM scratch AS dist
COPY --from=build /app/dist /

# Produção: nginx sem root (porta 8080), só com os arquivos estáticos. O Traefik faz o HTTPS
# e os headers de segurança; /api vai direto para a api, sem passar por aqui.
FROM nginxinc/nginx-unprivileged:1.30-alpine AS web
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
