import pytest
from app import app, sensor_data, handle_mqtt_message

@pytest.fixture
def client():
    return app.test_client()

def test_valid_mqtt_message(client):
    handle_mqtt_message('arduino/thermo', '{"value": 24.5}')
    assert sensor_data['arduino/thermo'] == {'value': 24.5}

def test_invalid_json_message(client):
    prev = sensor_data['arduino/thermo']
    handle_mqtt_message('arduino/thermo', 'not-json')
    handle_mqtt_message('arduino/thermo', 'not-json')
    assert sensor_data['arduino/thermo'] == prev

def test_unsupported_topic(client):
    handle_mqtt_message('arduino/unknown', '{"x": 1}')
    assert 'arduino/unknown' not in sensor_data

def test_index_route(client):
    assert client.get('/').status_code == 200

def test_api_sensors_route(client):
    r = client.get('/api/sensors')
    assert r.status_code == 200
    data = r.get_json()
    assert 'connected' in data and 'sensors' in data
