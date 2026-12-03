FROM node:20-alpine AS builder
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY . .
RUN npm run build

# المرحلة النهائية: تُنسخ ملفات البناء إلى volume مشترك يخدمه nginx الرئيسي
FROM alpine:3.19
COPY --from=builder /app/dist /dist
CMD ["sh", "-c", "rm -rf /app/dist/* && cp -r /dist/. /app/dist/ && echo 'تم نسخ ملفات الواجهة' && tail -f /dev/null"]
