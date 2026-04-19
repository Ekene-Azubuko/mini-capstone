FROM node:22-alpine AS build

WORKDIR /app/ui/voice-learning-dashboard

ARG VITE_API_BASE_URL=/api
ENV VITE_API_BASE_URL=${VITE_API_BASE_URL}

COPY ui/voice-learning-dashboard/package*.json ./
RUN npm ci

COPY ui/assets /app/ui/assets
COPY ui/voice-learning-dashboard ./
RUN npm run build

FROM nginx:1.27-alpine

COPY ui/voice-learning-dashboard/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/ui/voice-learning-dashboard/dist /usr/share/nginx/html

EXPOSE 80
