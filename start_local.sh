#!/bin/bash

echo "🚀 Iniciando entorno local (Azure + AWS)..."

# Iniciar Inventory API en segundo plano
echo "📦 Levantando Inventory Microservice (Puerto 8001)..."
source venv/Scripts/activate
cd inventory_microservice
uvicorn main:app --port 8001 --reload &
PID_INV=$!
cd ..

# Iniciar Agent Chat en segundo plano
echo "🤖 Levantando Agent Chat (Puerto 8000)..."
source venv/Scripts/activate
cd agent-chat
uvicorn main:app --port 8000 --reload &
PID_CHAT=$!
cd ..

# Función para cerrar los procesos de Python al detener el script
cleanup() {
    echo ""
    echo "🛑 Deteniendo todos los servicios..."
    kill $PID_INV
    kill $PID_CHAT
    exit
}

# Capturar Ctrl+C para limpiar los procesos
trap cleanup INT TERM EXIT

# Iniciar el Frontend (esto mantendrá la terminal ocupada)
echo "💻 Levantando Admin Dashboard de Angular..."
cd admin-dashboard
npm start
