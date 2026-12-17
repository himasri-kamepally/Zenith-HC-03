param(
    [string]$StackName = "hc03-lumera",
    [string]$Region = "ap-south-1",
    [string]$AwsProfile = "default",
    [string]$VpcId = "",
    [string]$SubnetIds = "",
    [string]$CertificateArn = "",
    [string]$BudgetAlertEmail = "",
    [string]$ImageTag = ""
)

$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..\..")).Path
$FullCodeDir = Join-Path $RepoRoot "FULL_CODE"
$TemplatePath = Join-Path $PSScriptRoot "hc03-lumera-stack.yaml"

if (-not $ImageTag) {
    $gitSha = (& git -C $RepoRoot rev-parse --short HEAD).Trim()
    if ($LASTEXITCODE -ne 0 -or -not $gitSha) { $gitSha = "v1" }
    $ImageTag = "hc03-$gitSha"
}

Write-Host "==> Checking AWS identity ($AwsProfile / $Region)..." -ForegroundColor Cyan
$identity = & aws sts get-caller-identity --profile $AwsProfile --region $Region --output json | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw "AWS authentication failed for profile '$AwsProfile'. Run 'aws login --profile $AwsProfile' or configure IAM credentials." }
$AccountId = $identity.Account
Write-Host "    Account: $AccountId | ARN: $($identity.Arn)"

Write-Host "==> Checking Docker daemon..." -ForegroundColor Cyan
& docker info *> $null
if ($LASTEXITCODE -ne 0) { throw "Docker daemon is not running. Start Docker Desktop before building/pushing the container image." }

if (-not $VpcId) {
    $VpcId = (& aws ec2 describe-vpcs --profile $AwsProfile --region $Region --filters "Name=isDefault,Values=true" --query "Vpcs[0].VpcId" --output text).Trim()
    if ($LASTEXITCODE -ne 0 -or -not $VpcId -or $VpcId -eq "None") {
        throw "Could not discover default VPC in $Region. Pass -VpcId explicitly."
    }
}
if (-not $SubnetIds) {
    $subnets = & aws ec2 describe-subnets --profile $AwsProfile --region $Region --filters "Name=vpc-id,Values=$VpcId" "Name=default-for-az,Values=true" --query "Subnets[0:2].SubnetId" --output text
    if ($LASTEXITCODE -ne 0 -or -not $subnets) {
        throw "Could not discover subnets for VPC $VpcId. Pass -SubnetIds 'subnet-a,subnet-b'."
    }
    $SubnetIds = ($subnets -split "\s+") -join ","
}

Write-Host "==> Building production React SPA bundle..." -ForegroundColor Cyan
Push-Location (Join-Path $FullCodeDir "frontend")
try {
    & npm run build
    if ($LASTEXITCODE -ne 0) { throw "Frontend Vite build failed." }
} finally {
    Pop-Location
}

Write-Host "==> Deploying/updating CloudFormation infrastructure stack ($StackName)..." -ForegroundColor Cyan
$paramOverrides = @(
    "VpcId=$VpcId",
    "SubnetIds=$SubnetIds",
    "ImageTag=$ImageTag"
)
if ($CertificateArn) { $paramOverrides += "CertificateArn=$CertificateArn" }
if ($BudgetAlertEmail) { $paramOverrides += "BudgetAlertEmail=$BudgetAlertEmail" }

& aws cloudformation deploy `
    --profile $AwsProfile `
    --region $Region `
    --stack-name $StackName `
    --template-file $TemplatePath `
    --capabilities CAPABILITY_IAM `
    --parameter-overrides $paramOverrides
if ($LASTEXITCODE -ne 0) { throw "CloudFormation deployment failed." }

$outputsJson = & aws cloudformation describe-stacks --profile $AwsProfile --region $Region --stack-name $StackName --query "Stacks[0].Outputs" --output json | ConvertFrom-Json
$outputs = @{}
foreach ($o in $outputsJson) { $outputs[$o.OutputKey] = $o.OutputValue }

$EcrUri = $outputs["EcrRepositoryUri"]
$Cluster = $outputs["ClusterName"]
$Service = $outputs["ServiceName"]
$ServiceUrl = $outputs["ServiceUrl"]

Write-Host "==> Logging in to ECR ($EcrUri)..." -ForegroundColor Cyan
$ecrDomain = "$AccountId.dkr.ecr.$Region.amazonaws.com"
& aws ecr get-login-password --profile $AwsProfile --region $Region | docker login --username AWS --password-stdin $ecrDomain
if ($LASTEXITCODE -ne 0) { throw "ECR docker login failed." }

Write-Host "==> Building and pushing image ${EcrUri}:${ImageTag}..." -ForegroundColor Cyan
Push-Location $RepoRoot
try {
    & docker build -f FULL_CODE/infra/aws/Dockerfile.cloud -t "${EcrUri}:${ImageTag}" -t "${EcrUri}:latest" .
    if ($LASTEXITCODE -ne 0) { throw "Docker build failed." }
    & docker push "${EcrUri}:${ImageTag}"
    if ($LASTEXITCODE -ne 0) { throw "Docker push failed." }
    & docker push "${EcrUri}:latest"
} finally {
    Pop-Location
}

Write-Host "==> Triggering ECS rolling deployment & waiting for stability..." -ForegroundColor Cyan
& aws ecs update-service --profile $AwsProfile --region $Region --cluster $Cluster --service $Service --force-new-deployment | Out-Null
if ($LASTEXITCODE -ne 0) { throw "ECS update-service failed." }
& aws ecs wait services-stable --profile $AwsProfile --region $Region --cluster $Cluster --services $Service
if ($LASTEXITCODE -ne 0) { throw "ECS service did not reach steady state." }

Write-Host "==> Verifying live readiness endpoint: $ServiceUrl/api/v1/health/ready" -ForegroundColor Green
$health = Invoke-RestMethod -Uri "$ServiceUrl/api/v1/health/ready" -TimeoutSec 30
$health | ConvertTo-Json -Depth 5

Write-Host ""
Write-Host "Deployment complete!" -ForegroundColor Green
Write-Host "  Public HTTPS URL : $ServiceUrl"
Write-Host "  Backup Bucket    : $($outputs['BackupBucketName'])"
Write-Host "  Android APK build: cd FULL_CODE\patient_app ; .\gradlew.bat assembleRelease -Phc03CloudUrl=$ServiceUrl"
