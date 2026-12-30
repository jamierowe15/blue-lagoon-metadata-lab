# SPDX-License-Identifier: MIT
ARG BASE=python:3.12-slim
FROM ${BASE}
WORKDIR /app
COPY python/ python/
RUN pip install --no-cache-dir ./python
COPY onboarding/ onboarding/
USER 65532:65532
ENTRYPOINT ["lagoon"]
