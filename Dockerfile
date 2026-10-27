FROM python:3.12-slim
WORKDIR /app
COPY requirements-lock.txt requirements-app.txt ./
RUN pip install --no-cache-dir -r requirements-lock.txt -r requirements-app.txt
COPY src ./src
ENV PYTHONPATH=/app/src SOLARPATH_DATA_DIR=/data
EXPOSE 8000
CMD ["python", "-m", "solarpath", "run", "--host", "0.0.0.0"]
