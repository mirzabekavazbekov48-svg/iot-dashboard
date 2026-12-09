from flask import Flask, render_template, jsonify
import threading
import paho.mqtt.client as mqtt
import json

app = Flask(__name__)
lock = threading.Lock()

TOPICS = ['arduino/thermo', 'arduino/distance', 'arduino/knob', 'arduino/movement', 'arduino/buttons']
sensor_data = {t: None for t in TOPICS}
mqtt_connected = False

def handle_mqtt_message(topic, payload):
    if topic not in sensor_data:
        return
    try:
        data = json.loads(payload)
        with lock:
            sensor_data[topic] = data
    except (ValueError, TypeError):
        pass

def on_connect(client, userdata, flags, rc, props):
    global mqtt_connected
    mqtt_connected = True
    client.subscribe([(t, 0) for t in TOPICS])

def on_disconnect(client, userdata, flags, rc, props):
    global mqtt_connected
    mqtt_connected = False

def on_message(client, userdata, msg):
    handle_mqtt_message(msg.topic, msg.payload.decode('utf-8', errors='replace'))

app.mqttc = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
app.mqttc.on_connect = on_connect
app.mqttc.on_disconnect = on_disconnect
app.mqttc.on_message = on_message

try:
    app.mqttc.connect_async('192.168.232.253', 1883, 60)
    app.mqttc.loop_start()
except Exception as e:
    print(f"Failed to connect to MQTT broker: {e}")

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/api/sensors')
def api_sensors():
    with lock:
        return jsonify({'connected': mqtt_connected, 'sensors': sensor_data})

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000)
