# A worker as a container, for any host. Build it from the repository folder:
#   docker build -f scripts/worker.Dockerfile -t reverseforge-worker .
# The image holds no credential and no project. See docs/WORKERS.md.
FROM python:3.12-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates libfreetype6 fontconfig && rm -rf /var/lib/apt/lists/*
COPY . /opt/src
RUN python /opt/src/scripts/setup-worker.py --into /opt/rf --authorized \
 && useradd --create-home worker && mkdir /work && chown worker /work
USER worker
WORKDIR /work
ENTRYPOINT ["/opt/rf/rf"]
