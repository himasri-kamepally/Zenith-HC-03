param(
    [string]$StackName = "hc03-lumera",
    [string]$Region = "ap-south-1",
    [string]$AwsProfile = "default",
    [switch]$ScaleToZeroOnly,
    [switch]$DeleteStack
)

$ErrorActionPreference = "Stop"

$outputsJson = & aws cloudformation describe-stacks --profile $AwsProfile --region $Region --stack-name $StackName --query "Stacks[0].Outputs" --output json | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw "Unable to inspect stack '$StackName'." }
$outputs = @{}
foreach ($o in $outputsJson) { $outputs[$o.OutputKey] = $o.OutputValue }

$Cluster = $outputs["ClusterName"]
$Service = $outputs["ServiceName"]

if ($ScaleToZeroOnly) {
    Write-Host "==> Scaling ECS service '$Service' down to 0 tasks (preserves EFS + S3 + ALB)..." -ForegroundColor Yellow
    & aws ecs update-service --profile $AwsProfile --region $Region --cluster $Cluster --service $Service --desired-count 0 | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "Failed to scale ECS service to 0." }
    exit 0
}

if ($DeleteStack) {
    Write-Host "==> Deleting CloudFormation stack '$StackName' (S3 bucket, ECR repo, EFS & Secrets Manager use DeletionPolicy: Retain)..." -ForegroundColor Red
    & aws cloudformation delete-stack --profile $AwsProfile --region $Region --stack-name $StackName
    & aws cloudformation wait stack-delete-complete --profile $AwsProfile --region $Region --stack-name $StackName
    Write-Host "Stack deleted. Review retained S3/ECR/EFS resources in AWS Console to eliminate all storage fees." -ForegroundColor Yellow
    exit 0
}

Write-Host "Specify either -ScaleToZeroOnly (stop Fargate compute billing) or -DeleteStack (tear down ALB/ECS/CloudFront)." -ForegroundColor Cyan
