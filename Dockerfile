FROM node:22-alpine AS build
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY web web
COPY sdk sdk
RUN npm run build
FROM node:22-alpine
WORKDIR /app
COPY --from=build /app/web/index.html /app/web/style.css /app/web/bundle.js ./web/
COPY service service
USER node
CMD ["node","service/app.mjs"]
