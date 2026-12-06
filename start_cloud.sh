#!/bin/bash
# start_cloud.sh
# Script para levantar los servicios Docker localmente pero forzando el uso de los servicios en la nube (Azure y AWS).

echo -e "\e[32mIniciando contenedores en modo PRODUCCIÓN (Nube)...\e[0m"

# Forzamos la variable de entorno y levantamos los contenedores
ENVIRONMENT=prod docker-compose up --scale ollama=0 --scale dynamodb-local=0 --scale ollama-init=0 -d

echo -e "\e[36mLos servicios se están ejecutando. El chatbot se conectará a Azure OpenAI y AWS DynamoDB.\e[0m"
echo -e "\e[33mPara ver los logs del chatbot en tiempo real, usa:\e[0m"
echo -e "\e[37mdocker-compose logs -f agent-chat\e[0m"
