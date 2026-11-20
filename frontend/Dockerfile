FROM node:22-alpine3.22 AS dev
WORKDIR /app
ENV NODE_ENV=dev
COPY package*.json ./
RUN npm ci
COPY . .
EXPOSE 5173 
CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0"]

FROM node:22-alpine3.22 AS build
WORKDIR /app
ARG VITE_API_BASE_URL=/api
COPY package*.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM nginxinc/nginx-unprivileged:stable-alpine AS prod
COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
HEALTHCHECK --interval=30s --timeout=3s CMD wget -qO- http://localhost:8080/ || exit 1
EXPOSE 8080
ENTRYPOINT ["nginx", "-g", "daemon off;"]