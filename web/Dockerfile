# Etapa 1: o Node gera os arquivos estáticos da interface em /app/dist
FROM node:22-alpine AS build
WORKDIR /app
# package*.json antes do resto para o Docker reaproveitar o cache do npm ci
COPY package*.json ./
RUN npm ci
COPY . .
RUN npm run build

# Etapa 2: imagem final só com o Nginx e os arquivos gerados (sem Node)
FROM nginx:alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
