param(
    [string]$StackName = "hc03-lumera",
    [string]$Region = "ap-south-1",
    [string]$AwsProfile = "default",
    [string]$TargetTaskDefinition = ""
)

$ErrorActionPreference = "Stop"

$outputsJson = & aws cloudformation describe-stacks --profile $AwsProfile --region $Region --stack-name $StackName --query "Stacks[0].Outputs" --output json | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw "Unable to inspect CloudFormation stack '$StackName'." }
$outputs = @{}
foreach ($o in $outputsJson) { $outputs[$o.OutputKey] = $o.OutputValue }

$Cluster = $outputs["ClusterName"]
$Service = $outputs["ServiceName"]

if (-not $TargetTaskDefinition) {
    $currentTd = (& aws ecs describe-services --profile $AwsProfile --region $Region --cluster $Cluster --services $Service --query "services[0].taskDefinition" --output text).Trim()
    $family = ($currentTd -split ":")[0].Split("/")[-1]
    $currentRev = [int](($currentTd -split ":")[-1])
    if ($currentRev -le 1) { throw "Current task definition is revision $currentRev; no prior revision exists to roll back to." }
    $TargetTaskDefinition = "${family}:$($currentRev - 1)"
}

Write-Host "==> Rolling back ECS service '$Service' to task definition '$TargetTaskDefinition'..." -ForegroundColor Yellow
& aws ecs update-service --profile $AwsProfile --region $Region --cluster $Cluster --service $Service --task-definition $TargetTaskDefinition | Out-Null
if ($LASTEXITCODE -ne 0) { throw "ECS rollback update-service failed." }
& aws ecs wait services-stable --profile $AwsProfile --region $Region --cluster $Cluster --services $Service
if ($LASTEXITCODE -ne 0) { throw "ECS service did not stabilize after rollback." }
Write-Host "Rollback complete: $TargetTaskDefinition" -ForegroundColor Green
