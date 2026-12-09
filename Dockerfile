FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
EXPOSE 5000
ENV MQTT_BROKER=192.168.232.253
ENV MQTT_PORT=1883
CMD ["python", "app.py"]
