param(
    [string]$StackName = "hc03-lumera-free",
    [string]$Region = "ap-south-1",
    [string]$AwsProfile = "default",
    [string]$VpcId = "",
    [string]$SubnetId = "",
    [ValidateSet("t2.micro", "t3.micro", "t3.small")]
    [string]$InstanceType = "t2.micro",
    [ValidateSet("true", "false")]
    [string]$EnableCloudFront = "false"
)

$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..\..")).Path
$FullCodeDir = Join-Path $RepoRoot "FULL_CODE"
$TemplatePath = Join-Path $PSScriptRoot "hc03-lumera-ec2-freetier.yaml"

Write-Host "==> Checking AWS identity ($AwsProfile / $Region)..." -ForegroundColor Cyan
$identity = & aws sts get-caller-identity --profile $AwsProfile --region $Region --output json | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw "AWS authentication failed for profile '$AwsProfile'." }
Write-Host "    Account: $($identity.Account) | ARN: $($identity.Arn)"

if (-not $VpcId) {
    $VpcId = (& aws ec2 describe-vpcs --profile $AwsProfile --region $Region --filters "Name=isDefault,Values=true" --query "Vpcs[0].VpcId" --output text).Trim()
    if ($LASTEXITCODE -ne 0 -or -not $VpcId -or $VpcId -eq "None") {
        throw "Could not discover default VPC in $Region. Pass -VpcId explicitly."
    }
}
if (-not $SubnetId) {
    $SubnetId = (& aws ec2 describe-subnets --profile $AwsProfile --region $Region --filters "Name=vpc-id,Values=$VpcId" "Name=default-for-az,Values=true" --query "Subnets[0].SubnetId" --output text).Trim()
    if ($LASTEXITCODE -ne 0 -or -not $SubnetId -or $SubnetId -eq "None") {
        throw "Could not discover default subnet in $VpcId. Pass -SubnetId explicitly."
    }
}

Write-Host "==> Building production React SPA bundle..." -ForegroundColor Cyan
Push-Location (Join-Path $FullCodeDir "frontend")
try {
    & npm run build
    if ($LASTEXITCODE -ne 0) { throw "Frontend Vite build failed." }
} finally {
    Pop-Location
}

Write-Host "==> Packaging lightweight deploy tarball (no Docker required)..." -ForegroundColor Cyan
$stageDir = Join-Path $env:TEMP "hc03-deploy-stage"
$tarPath = Join-Path $env:TEMP "hc03-deploy-bundle.tar.gz"
Remove-Item -Path $stageDir -Recurse -Force -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Path $stageDir | Out-Null

# Stage only clean cloud runtime files (exclude local DBs, hardware_investigation, node_modules, .venv, APKs)
New-Item -ItemType Directory -Path (Join-Path $stageDir "models") | Out-Null
Copy-Item -Path (Join-Path $RepoRoot "models\production") -Destination (Join-Path $stageDir "models\production") -Recurse -Force
Copy-Item -Path (Join-Path $RepoRoot "submission") -Destination (Join-Path $stageDir "submission") -Recurse -Force
Copy-Item -Path (Join-Path $RepoRoot "H3_30Day_Readmission_Risk") -Destination (Join-Path $stageDir "H3_30Day_Readmission_Risk") -Recurse -Force
New-Item -ItemType Directory -Path (Join-Path $stageDir "FULL_CODE") | Out-Null
foreach ($sub in @("configs", "requirements.txt", "pyproject.toml", "src", "reports")) {
    $src = Join-Path $FullCodeDir $sub
    if (Test-Path $src) { Copy-Item -Path $src -Destination (Join-Path $stageDir "FULL_CODE\$sub") -Recurse -Force }
}
New-Item -ItemType Directory -Path (Join-Path $stageDir "FULL_CODE\frontend") | Out-Null
Copy-Item -Path (Join-Path $FullCodeDir "frontend\dist") -Destination (Join-Path $stageDir "FULL_CODE\frontend\dist") -Recurse -Force

Remove-Item -Path (Join-Path $stageDir "FULL_CODE\reports\exports") -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item -Path (Join-Path $stageDir "FULL_CODE\reports\phase6_screenshots") -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item -Path (Join-Path $stageDir "FULL_CODE\reports\redesign_screenshots") -Recurse -Force -ErrorAction SilentlyContinue

& tar -czf $tarPath -C $stageDir .
if ($LASTEXITCODE -ne 0) { throw "Failed creating tar.gz bundle." }

Write-Host "==> Deploying/updating CloudFormation stack ($StackName, $InstanceType)..." -ForegroundColor Cyan
& aws cloudformation deploy `
    --profile $AwsProfile `
    --region $Region `
    --stack-name $StackName `
    --template-file $TemplatePath `
    --capabilities CAPABILITY_IAM `
    --parameter-overrides "VpcId=$VpcId" "SubnetId=$SubnetId" "InstanceType=$InstanceType" "EnableCloudFront=$EnableCloudFront" "DeployArchiveKey=artifacts/hc03-deploy-bundle.tar.gz"
if ($LASTEXITCODE -ne 0) { throw "CloudFormation deploy failed." }

$outputsJson = & aws cloudformation describe-stacks --profile $AwsProfile --region $Region --stack-name $StackName --query "Stacks[0].Outputs" --output json | ConvertFrom-Json
$outputs = @{}
foreach ($o in $outputsJson) { $outputs[$o.OutputKey] = $o.OutputValue }

$bucket = $outputs["BackupBucketName"]
Write-Host "==> Uploading deploy bundle to s3://$bucket/artifacts/hc03-deploy-bundle.tar.gz ..." -ForegroundColor Cyan
& aws s3 cp $tarPath "s3://$bucket/artifacts/hc03-deploy-bundle.tar.gz" --profile $AwsProfile --region $Region --sse AES256
if ($LASTEXITCODE -ne 0) { throw "S3 artifact upload failed." }

Write-Host "Stack provisioned!" -ForegroundColor Green
Write-Host "  Public IP      : $($outputs['PublicIp'])"
Write-Host "  HTTPS URL      : $($outputs['ServiceUrl'])"
Write-Host "  Backup Bucket  : $bucket"
