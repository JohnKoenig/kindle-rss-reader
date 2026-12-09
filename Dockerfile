FROM python:3.13-slim
ENV PYTHONUNBUFFERED=1 PORT=8080
WORKDIR /app
COPY kindle_reader ./kindle_reader
RUN useradd --system --uid 10001 reader
USER reader
EXPOSE 8080
HEALTHCHECK --interval=60s --timeout=5s CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8080/login',timeout=4)"
CMD ["python", "-m", "kindle_reader"]
