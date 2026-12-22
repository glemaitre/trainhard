# Pixi-based API image: the environment comes from `pixi.lock`, never from pip.
# It installs the `prod` environment (runtime dependencies only). `trainhard` and
# `trainhard-hub` are editable PyPI dependencies pointing at `trainhard/` and
# `hub/`, so both source trees must sit at the same absolute path in the build
# and runtime stages.
FROM ghcr.io/prefix-dev/pixi:0.87.0 AS build

WORKDIR /app
COPY pixi.toml pixi.lock ./
COPY alembic.ini ./
COPY trainhard/ trainhard/
COPY hub/ hub/
RUN pixi install --locked -e prod

# Self-contained activation script, so the runtime stage needs no pixi binary.
RUN pixi shell-hook -e prod -s bash > /shell-hook
RUN printf '#!/bin/bash\n' > /entrypoint.sh && cat /shell-hook >> /entrypoint.sh && printf 'exec "$@"\n' >> /entrypoint.sh && chmod +x /entrypoint.sh

FROM debian:bookworm-slim AS runtime

WORKDIR /app
COPY --from=build /app/.pixi/envs/prod /app/.pixi/envs/prod
COPY --from=build /app/trainhard /app/trainhard
COPY --from=build /app/hub /app/hub
COPY --from=build /app/alembic.ini /app/alembic.ini
COPY --from=build /entrypoint.sh /entrypoint.sh

ENV TRAINHARD__ENV=production
# Nothing in the image needs to write, so the API runs unprivileged.
USER 10001:10001
EXPOSE 8000
ENTRYPOINT ["/entrypoint.sh"]
CMD ["uvicorn", "trainhard_hub.interfaces.http.app:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
