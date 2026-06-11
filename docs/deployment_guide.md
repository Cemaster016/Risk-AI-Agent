# Deployment Guide — Risk AI Agent

## Prerequisites

- Azure subscription with the following services provisioned:
  - Azure OpenAI Service (GPT-4o deployment + text-embedding-ada-002)
  - Azure AI Search (Standard tier for semantic search)
  - Azure CosmosDB (NoSQL API)
  - Azure Key Vault
  - Azure Blob Storage
  - Azure Container Apps or Azure App Service

- Python 3.11+
- Docker (for containerised deployment)
- Azure CLI (`az`) installed and authenticated

---

## Step 1: Provision Azure Resources

```bash
# Login to Azure
az login

# Create resource group
az group create --name rg-risk-ai-agent --location uksouth

# Create Azure OpenAI resource
az cognitiveservices account create \
  --name your-resource \
  --resource-group rg-risk-ai-agent \
  --kind OpenAI \
  --sku S0 \
  --location uksouth

# Create Azure AI Search
az search service create \
  --name your-search-service \
  --resource-group rg-risk-ai-agent \
  --sku standard \
  --location uksouth

# Create CosmosDB account
az cosmosdb create \
  --name your-cosmos \
  --resource-group rg-risk-ai-agent \
  --kind GlobalDocumentDB \
  --locations regionName=uksouth

# Create Key Vault
az keyvault create \
  --name your-keyvault \
  --resource-group rg-risk-ai-agent \
  --location uksouth

# Create Storage Account
az storage account create \
  --name youraccount \
  --resource-group rg-risk-ai-agent \
  --location uksouth \
  --sku Standard_LRS
```

---

## Step 2: Configure CosmosDB

Create the required databases and containers:

```bash
# Create database
az cosmosdb sql database create \
  --account-name your-cosmos \
  --resource-group rg-risk-ai-agent \
  --name RiskAIAgent

# Create Conversations container (partition key: /branch_code, TTL: 86400)
az cosmosdb sql container create \
  --account-name your-cosmos \
  --resource-group rg-risk-ai-agent \
  --database-name RiskAIAgent \
  --name Conversations \
  --partition-key-path /branch_code \
  --default-ttl 86400

# Create UserProfiles container
az cosmosdb sql container create \
  --account-name your-cosmos \
  --resource-group rg-risk-ai-agent \
  --database-name RiskAIAgent \
  --name UserProfiles \
  --partition-key-path /email

# Create AuditLog container
az cosmosdb sql container create \
  --account-name your-cosmos \
  --resource-group rg-risk-ai-agent \
  --database-name RiskAIAgent \
  --name AuditLog \
  --partition-key-path /partition_key

# Create CAMHistory container
az cosmosdb sql container create \
  --account-name your-cosmos \
  --resource-group rg-risk-ai-agent \
  --database-name RiskAIAgent \
  --name CAMHistory \
  --partition-key-path /branch_code
```

---

## Step 3: Deploy Azure OpenAI Models

```bash
# Deploy GPT-4o
az cognitiveservices account deployment create \
  --name your-resource \
  --resource-group rg-risk-ai-agent \
  --deployment-name gpt-4o \
  --model-name gpt-4o \
  --model-version "2024-05-13" \
  --model-format OpenAI \
  --sku-capacity 30 \
  --sku-name Standard

# Deploy text-embedding-ada-002
az cognitiveservices account deployment create \
  --name your-resource \
  --resource-group rg-risk-ai-agent \
  --deployment-name text-embedding-ada-002 \
  --model-name text-embedding-ada-002 \
  --model-version "2" \
  --model-format OpenAI \
  --sku-capacity 30 \
  --sku-name Standard
```

---

## Step 4: Create the Search Index

```bash
cd risk-ai-agent
python -c "from indexer.document_indexer import DocumentIndexer; DocumentIndexer().create_index()"
```

---

## Step 5: Configure Environment

```bash
cp .env.example .env
# Edit .env with your actual Azure resource values
```

---

## Step 6: Build and Deploy Container

```bash
# Build Docker image
docker build -t risk-ai-agent:latest .

# Tag for Azure Container Registry
docker tag risk-ai-agent:latest youracr.azurecr.io/risk-ai-agent:latest

# Push to ACR
az acr login --name youracr
docker push youracr.azurecr.io/risk-ai-agent:latest

# Deploy to Azure Container Apps
az containerapp create \
  --name risk-ai-agent \
  --resource-group rg-risk-ai-agent \
  --environment your-container-env \
  --image youracr.azurecr.io/risk-ai-agent:latest \
  --target-port 8000 \
  --ingress external \
  --env-vars-file .env
```

---

## Step 7: Verify Deployment

```bash
# Health check
curl https://your-app-url/health

# Expected response:
# {"status": "healthy", "version": "1.0.0", "services": {...}}
```

---

## Security Checklist

- [ ] All secrets stored in Azure Key Vault
- [ ] Managed Identity enabled for the container app
- [ ] Network access restricted to VNet
- [ ] CORS configured for allowed origins only
- [ ] API authentication enabled (Azure AD)
- [ ] CosmosDB firewall rules configured
- [ ] Storage account access restricted
- [ ] Audit logging verified in AuditLog container
- [ ] Branch-scoped RBAC tested across all roles
