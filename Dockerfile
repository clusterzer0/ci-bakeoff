# Runtime image. The binary is built by `ci/stage.sh build` in the pinned rust image (same Debian release, so same glibc) and
# placed next to this file in dist/.
FROM debian:trixie-slim
ARG GIT_SHA=dev
ENV GIT_SHA=${GIT_SHA}
COPY bakeoff-service /usr/local/bin/bakeoff-service
USER 10001
EXPOSE 8080
ENTRYPOINT ["/usr/local/bin/bakeoff-service"]
