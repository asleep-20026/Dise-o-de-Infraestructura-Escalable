param(
    [string]$ResourceGroup = "rg-khronos-agent-p3",
    [string]$Location = "eastus2",
    [string]$Suffix = "5f98",
    [switch]$SkipCodeDeploy
)

$ErrorActionPreference = "Stop"

function Invoke-AzExists([scriptblock]$Cmd) {
    $prev = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $out = & $Cmd 2>$null
        if ($LASTEXITCODE -eq 0 -and -not [string]::IsNullOrWhiteSpace(($out | Out-String))) {
            return $true
        }
        return $false
    } finally {
        $ErrorActionPreference = $prev
    }
}

$StorageAccount = "stkhronosp3$Suffix"
$LogAnalytics = "law-khronos-p3-$Suffix"
$AppInsights = "appi-khronos-p3-$Suffix"
$KeyVault = "kv-khronos-p3-$Suffix"
$CosmosAccount = "cosmos-khronos-p3-$Suffix"
$CosmosDatabase = "khronos-db"
$FunctionApp = "func-khronos-p3-$Suffix"
$PlanFallback = "asp-khronos-p3-$Suffix"

Write-Host "=== 1. Verificando sesion Azure ===" -ForegroundColor Cyan
$subId = az account show --query id -o tsv
if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($subId)) {
    throw "No hay sesion activa en Azure CLI. Ejecuta 'az login'."
}
Write-Host "Suscripcion activa: $subId | Region: $Location"

Write-Host "=== 2. Registrando Resource Providers necesarios ===" -ForegroundColor Cyan
$providers = @(
    "Microsoft.Storage",
    "Microsoft.Web",
    "Microsoft.OperationalInsights",
    "Microsoft.Insights",
    "Microsoft.KeyVault",
    "Microsoft.DocumentDB"
)
foreach ($p in $providers) {
    $state = az provider show -n $p --query registrationState -o tsv 2>$null
    if ($state -ne "Registered") {
        Write-Host "Registrando $p..."
        az provider register --namespace $p --wait | Out-Null
    } else {
        Write-Host "$p ya esta Registered."
    }
}

Write-Host "=== 3. Creando Resource Group $ResourceGroup ===" -ForegroundColor Cyan
az group create --name $ResourceGroup --location $Location --output none
if ($LASTEXITCODE -ne 0) { throw "Error creando Resource Group" }

Write-Host "=== 4. Creando Storage Account $StorageAccount ===" -ForegroundColor Cyan
if (-not (Invoke-AzExists { az storage account show -n $StorageAccount -g $ResourceGroup --query name -o tsv })) {
    az storage account create `
        --name $StorageAccount `
        --resource-group $ResourceGroup `
        --location $Location `
        --sku Standard_LRS `
        --kind StorageV2 `
        --min-tls-version TLS1_2 `
        --allow-blob-public-access false `
        --output none
    if ($LASTEXITCODE -ne 0) { throw "Error creando Storage Account" }
}
$storageConn = az storage account show-connection-string -n $StorageAccount -g $ResourceGroup --query connectionString -o tsv

Write-Host "=== 5. Creando Log Analytics y Application Insights ===" -ForegroundColor Cyan
if (-not (Invoke-AzExists { az monitor log-analytics workspace show -g $ResourceGroup -n $LogAnalytics --query name -o tsv })) {
    az monitor log-analytics workspace create `
        --resource-group $ResourceGroup `
        --workspace-name $LogAnalytics `
        --location $Location `
        --retention-time 30 `
        --output none
    if ($LASTEXITCODE -ne 0) { throw "Error creando Log Analytics" }
}
$lawId = az monitor log-analytics workspace show -g $ResourceGroup -n $LogAnalytics --query id -o tsv

$prevEap = $ErrorActionPreference
$ErrorActionPreference = "Continue"
az extension add --name application-insights --yes 2>$null | Out-Null
$ErrorActionPreference = $prevEap

if (-not (Invoke-AzExists { az monitor app-insights component show --app $AppInsights -g $ResourceGroup --query name -o tsv })) {
    az monitor app-insights component create `
        --app $AppInsights `
        --location $Location `
        --resource-group $ResourceGroup `
        --workspace $lawId `
        --kind web `
        --application-type web `
        --output none
    if ($LASTEXITCODE -ne 0) { throw "Error creando Application Insights" }
}
$appiConn = az monitor app-insights component show --app $AppInsights -g $ResourceGroup --query connectionString -o tsv

Write-Host "=== 6. Creando Key Vault $KeyVault ===" -ForegroundColor Cyan
if (-not (Invoke-AzExists { az keyvault show -n $KeyVault -g $ResourceGroup --query name -o tsv })) {
    az keyvault create `
        --name $KeyVault `
        --resource-group $ResourceGroup `
        --location $Location `
        --enable-rbac-authorization true `
        --retention-days 7 `
        --output none
    if ($LASTEXITCODE -ne 0) { throw "Error creando Key Vault" }
}
$kvId = az keyvault show -n $KeyVault -g $ResourceGroup --query id -o tsv

$prevEap = $ErrorActionPreference
$ErrorActionPreference = "Continue"
$userObjId = az ad signed-in-user show --query id -o tsv 2>$null
if ($userObjId) {
    az role assignment create `
        --assignee-object-id $userObjId `
        --assignee-principal-type User `
        --role "Key Vault Secrets Officer" `
        --scope $kvId `
        --output none 2>$null
}
$ErrorActionPreference = $prevEap

Write-Host "=== 7. Creando Function App $FunctionApp ===" -ForegroundColor Cyan
if (-not (Invoke-AzExists { az functionapp show -n $FunctionApp -g $ResourceGroup --query name -o tsv })) {
    Write-Host "Intentando Flex Consumption (Python 3.12) en $Location..."
    $prevEap = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    az functionapp create `
        --resource-group $ResourceGroup `
        --name $FunctionApp `
        --flexconsumption-location $Location `
        --runtime python `
        --runtime-version 3.12 `
        --functions-version 4 `
        --storage-account $StorageAccount `
        --app-insights $AppInsights `
        --instance-memory 2048 `
        --output none 2>&1 | Out-Null
    $flexExit = $LASTEXITCODE
    $ErrorActionPreference = $prevEap

    if ($flexExit -ne 0) {
        Write-Warning "Flex Consumption no disponible/restringido en esta suscripcion. Activando Plan B: Linux App Service Plan B1..."
        if (-not (Invoke-AzExists { az appservice plan show -n $PlanFallback -g $ResourceGroup --query name -o tsv })) {
            az appservice plan create `
                --name $PlanFallback `
                --resource-group $ResourceGroup `
                --location $Location `
                --is-linux `
                --sku B1 `
                --output none
            if ($LASTEXITCODE -ne 0) { throw "Error creando App Service Plan B1" }
        }
        az functionapp create `
            --resource-group $ResourceGroup `
            --name $FunctionApp `
            --plan $PlanFallback `
            --os-type Linux `
            --runtime python `
            --runtime-version 3.12 `
            --functions-version 4 `
            --storage-account $StorageAccount `
            --app-insights $AppInsights `
            --output none
        if ($LASTEXITCODE -ne 0) { throw "Fallo la creacion de Function App incluso en Plan B1" }
    }
}

Write-Host "=== 8. Configurando Managed Identity, RBAC y App Settings ===" -ForegroundColor Cyan
$principalId = az functionapp identity assign -n $FunctionApp -g $ResourceGroup --query principalId -o tsv
$stId = az storage account show -n $StorageAccount -g $ResourceGroup --query id -o tsv

$prevEap = $ErrorActionPreference
$ErrorActionPreference = "Continue"
foreach ($role in @("Storage Blob Data Owner", "Storage Queue Data Contributor", "Storage Table Data Contributor")) {
    az role assignment create --assignee-object-id $principalId --assignee-principal-type ServicePrincipal --role $role --scope $stId --output none 2>$null
}
az role assignment create --assignee-object-id $principalId --assignee-principal-type ServicePrincipal --role "Key Vault Secrets User" --scope $kvId --output none 2>$null
$ErrorActionPreference = $prevEap

az functionapp config appsettings delete `
    --name $FunctionApp `
    --resource-group $ResourceGroup `
    --setting-names "AzureWebJobsFeatureFlags" `
    --output none 2>$null

az functionapp config appsettings set `
    --name $FunctionApp `
    --resource-group $ResourceGroup `
    --settings "KHRONOS_STORAGE_CONNECTION_STRING=$storageConn" "APPLICATIONINSIGHTS_CONNECTION_STRING=$appiConn" `
    --output none
if ($LASTEXITCODE -ne 0) { throw "Error configurando App Settings" }

if (-not $SkipCodeDeploy) {
    Write-Host "=== 9. Empaquetando (POSIX zip) y desplegando azure-functions/ ===" -ForegroundColor Cyan
    $repoRoot = Split-Path -Parent $PSScriptRoot
    $funcDir = Join-Path $repoRoot "azure-functions"
    $tempZip = Join-Path $env:TEMP "khronos-functions-deploy.zip"
    if (Test-Path $tempZip) { Remove-Item $tempZip -Force }

    $stageDir = Join-Path $env:TEMP "khronos-func-stage"
    if (Test-Path $stageDir) { Remove-Item $stageDir -Recurse -Force }
    New-Item -ItemType Directory -Path $stageDir | Out-Null

    Get-ChildItem $funcDir -Force | Where-Object {
        $_.Name -notin @("__pycache__", ".venv", "venv", "local.settings.json", ".pytest_cache", ".python_packages")
    } | ForEach-Object {
        Copy-Item $_.FullName -Destination $stageDir -Recurse -Force
    }
    Get-ChildItem $stageDir -Recurse -Directory -Filter "__pycache__" | Remove-Item -Recurse -Force

    $pyExe = Join-Path $repoRoot "venv\Scripts\python.exe"
    if (-not (Test-Path $pyExe)) { $pyExe = "python" }
    $zipScript = @"
import os, zipfile, stat
root = r'$stageDir'
out_zip = r'$tempZip'
with zipfile.ZipFile(out_zip, 'w', zipfile.ZIP_DEFLATED) as zf:
    for dirpath, dirnames, filenames in os.walk(root):
        rel_dir = os.path.relpath(dirpath, root).replace(os.sep, '/')
        if rel_dir != '.':
            di = zipfile.ZipInfo(rel_dir + '/')
            di.external_attr = (stat.S_IFDIR | 0o755) << 16
            zf.writestr(di, b'')
        for fn in filenames:
            full = os.path.join(dirpath, fn)
            rel = os.path.relpath(full, root).replace(os.sep, '/')
            zi = zipfile.ZipInfo(rel)
            zi.external_attr = (stat.S_IFREG | 0o644) << 16
            with open(full, 'rb') as f:
                zf.writestr(zi, f.read())
"@
    & $pyExe -c $zipScript
    if ($LASTEXITCODE -ne 0) { throw "Error empaquetando ZIP POSIX" }
    az functionapp deployment source config-zip `
        --resource-group $ResourceGroup `
        --name $FunctionApp `
        --src $tempZip `
        --build-remote true `
        --timeout 600 `
        --output none
    if ($LASTEXITCODE -ne 0) { throw "Error desplegando codigo a Function App" }

    Remove-Item $tempZip -Force -ErrorAction SilentlyContinue
    Remove-Item $stageDir -Recurse -Force -ErrorAction SilentlyContinue
}

Write-Host "=== 10. Respaldando secretos en Key Vault (sin impresion en consola) ===" -ForegroundColor Cyan
$prevEap = $ErrorActionPreference
$ErrorActionPreference = "Continue"
$funcHostKey = az functionapp keys list -n $FunctionApp -g $ResourceGroup --query "functionKeys.default" -o tsv 2>$null
if ($funcHostKey) {
    az keyvault secret set --vault-name $KeyVault --name "FunctionAppHostKey" --value $funcHostKey --output none
}
if ($appiConn) {
    az keyvault secret set --vault-name $KeyVault --name "AppInsightsConnectionString" --value $appiConn --output none
}

Write-Host "=== 11. Verificando Cosmos DB Serverless ($CosmosAccount) ===" -ForegroundColor Cyan
if (-not (Invoke-AzExists { az cosmosdb show -g $ResourceGroup -n $CosmosAccount --query name -o tsv })) {
    az cosmosdb create --name $CosmosAccount --resource-group $ResourceGroup --kind GlobalDocumentDB --locations regionName=$Location failoverPriority=0 isZoneRedundant=False --capabilities EnableServerless --default-consistency-level Session --output none
    az cosmosdb sql database create -g $ResourceGroup -a $CosmosAccount -n $CosmosDatabase --output none
    az cosmosdb sql container create -g $ResourceGroup -a $CosmosAccount -d $CosmosDatabase -n "TazasChatHistory" --partition-key-path "/partition_key" --output none
    az cosmosdb sql container create -g $ResourceGroup -a $CosmosAccount -d $CosmosDatabase -n "TazasContacts" --partition-key-path "/phone_number" --output none
    az cosmosdb sql container create -g $ResourceGroup -a $CosmosAccount -d $CosmosDatabase -n "TazasProducts" --partition-key-path "/id" --output none
}
$cosmosEndpoint = az cosmosdb show -g $ResourceGroup -n $CosmosAccount --query "documentEndpoint" -o tsv 2>$null
$cosmosKey = az cosmosdb keys list -g $ResourceGroup -n $CosmosAccount --type keys --query "primaryMasterKey" -o tsv 2>$null
if ($cosmosEndpoint) { az keyvault secret set --vault-name $KeyVault --name "CosmosDbEndpoint" --value $cosmosEndpoint --output none }
if ($cosmosKey) { az keyvault secret set --vault-name $KeyVault --name "CosmosDbKey" --value $cosmosKey --output none }
$ErrorActionPreference = $prevEap

$hostName = az functionapp show -n $FunctionApp -g $ResourceGroup --query "properties.defaultHostName" -o tsv
Write-Host "Despliegue completado: https://$hostName" -ForegroundColor Green
