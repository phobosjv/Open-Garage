FROM node:24-alpine AS build

WORKDIR /app

COPY package*.json ./
RUN npm ci

COPY . .
RUN npm run build

FROM nginx:alpine

COPY --from=build /app/dist /usr/share/nginx/html
# La licencia de la letra obliga a que la acompañe.
COPY --from=build /app/node_modules/@fontsource/barlow/LICENSE /usr/share/nginx/html/licencias/barlow.txt
COPY nginx.conf /etc/nginx/conf.d/default.conf

EXPOSE 80
