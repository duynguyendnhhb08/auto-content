FROM python:3.13-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY static ./static
COPY run.py .

RUN mkdir -p /app/data

EXPOSE 8088
CMD ["python", "run.py", "--host", "0.0.0.0", "--port", "8088", "--no-browser"]
