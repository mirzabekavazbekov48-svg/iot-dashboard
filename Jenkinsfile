pipeline {
    agent any
    environment {
        PATH = "/opt/anaconda3/envs/aider-ai/bin:/usr/local/bin:/opt/homebrew/bin:${env.PATH}"
    }
    stages {
        stage('Checkout') {
            steps {
                checkout scm
            }
        }
        stage('Validate Syntax') {
            steps {
                sh '/opt/anaconda3/envs/aider-ai/bin/python -m py_compile app.py test_app.py'
            }
        }
        stage('Test') {
            steps {
                sh '/opt/anaconda3/envs/aider-ai/bin/python -m pytest -v'
            }
        }
        stage('Build') {
            steps {
                sh 'docker build -t iot-dashboard .'
            }
        }
        stage('Deploy') {
            steps {
                sh 'docker rm -f iot-dashboard || true'
                sh 'docker run -d --name iot-dashboard -p 5050:5000 iot-dashboard'
            }
        }
        stage('Verify') {
            steps {
                sh 'sleep 3 && curl -f http://localhost:5050/ && curl -f http://localhost:5050/api/sensors'
            }
        }
    }
}
