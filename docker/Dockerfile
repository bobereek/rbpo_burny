FROM postgres:17-alpine@sha256:69bacad2d537e24ac7f3e54cf875c3f0c2e8a985a40db3f63d27ab777748cd67 AS server
RUN rm /usr/local/bin/gosu
USER postgres

FROM server AS wildburny
COPY --chmod=0444 init.sql /docker-entrypoint-initdb.d/01-wildburny.sql
