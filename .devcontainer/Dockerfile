FROM eclipse-temurin:25-jdk AS ghidra-jdk
FROM mcr.microsoft.com/devcontainers/python:1-3.12-bookworm
COPY --from=ghidra-jdk /opt/java/openjdk /opt/jdk25
ENV JAVA_HOME=/opt/jdk25
ENV PATH="/opt/jdk25/bin:${PATH}"
RUN apt-get update && apt-get install -y --no-install-recommends gcc binutils curl unzip ca-certificates && rm -rf /var/lib/apt/lists/*
