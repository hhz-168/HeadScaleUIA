FROM python:3.12-alpine
WORKDIR /app
COPY server.py ./
COPY static ./static
ENV PORT=3000 DATA_DIR=/data
EXPOSE 3000
CMD ["python3", "server.py"]
