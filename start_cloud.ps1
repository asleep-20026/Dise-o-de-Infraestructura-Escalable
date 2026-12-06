# start_cloud.ps1
# Script para levantar los servicios Docker localmente pero forzando el uso de los servicios en la nube (Azure y AWS).

# Forzamos la variable de entorno a "prod"
$env:ENVIRONMENT="prod"

Write-Host "Iniciando contenedores en modo PRODUCCIÓN (Nube)..." -ForegroundColor Green

# Levantamos los contenedores sin encender Ollama ni Dynamo Local
docker-compose up --scale ollama=0 --scale dynamodb-local=0 --scale ollama-init=0 -d

Write-Host "Los servicios se están ejecutando. El chatbot se conectará a Azure OpenAI y AWS DynamoDB." -ForegroundColor Cyan
Write-Host "Para ver los logs del chatbot en tiempo real, usa:" -ForegroundColor Yellow
Write-Host "docker-compose logs -f agent-chat" -ForegroundColor White
