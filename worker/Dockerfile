FROM node:20-slim

WORKDIR /app

COPY package.json .
RUN npm install

COPY worker.js .

EXPOSE 3000

CMD ["node", "worker.js"]
