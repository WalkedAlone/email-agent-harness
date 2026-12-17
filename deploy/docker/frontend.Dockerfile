FROM node:24-alpine AS builder

ARG APP=user-web
ARG NEXT_PUBLIC_API_BASE_URL=http://localhost:8000
ARG NEXT_PUBLIC_USER_WEB_URL=http://localhost:3000
ENV NEXT_PUBLIC_API_BASE_URL=$NEXT_PUBLIC_API_BASE_URL
ENV NEXT_PUBLIC_USER_WEB_URL=$NEXT_PUBLIC_USER_WEB_URL
ENV NEXT_TELEMETRY_DISABLED=1

WORKDIR /repo

COPY frontend/package.json frontend/package-lock.json frontend/tsconfig.base.json ./
COPY frontend/apps ./apps
COPY frontend/packages ./packages

RUN --mount=type=cache,target=/root/.npm npm ci --no-audit --no-fund \
    && npm run build --workspace @harness/${APP}

FROM node:24-alpine AS runner
ARG APP=user-web
ENV NEXT_TELEMETRY_DISABLED=1
ENV APP=${APP}
WORKDIR /repo

COPY --from=builder /repo /repo

EXPOSE 3000 3001

CMD ["sh", "-c", "if [ \"$APP\" = \"admin-web\" ]; then npm run start --workspace @harness/admin-web -- -p 3001; else npm run start --workspace @harness/user-web -- -p 3000; fi"]
