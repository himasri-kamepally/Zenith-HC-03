param(
    [string]$StackName = "hc03-lumera",
    [string]$Region = "ap-south-1",
    [string]$AwsProfile = "default",
    [string]$DbPath = "FULL_CODE/data/h3_app.db",
    [string]$LocalBackupDir = "FULL_CODE/data/backups",
    [switch]$VerifyRestore
)

$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..\..")).Path
$PythonExe = Join-Path $RepoRoot ".venv\Scripts\python.exe"
$BucketName = (& aws cloudformation describe-stacks --profile $AwsProfile --region $Region --stack-name $StackName --query "Stacks[0].Outputs[?OutputKey=='BackupBucketName'].OutputValue" --output text).Trim()
if ($LASTEXITCODE -ne 0 -or -not $BucketName -or $BucketName -eq "None") {
    throw "Unable to read BackupBucketName from CloudFormation stack '$StackName'."
}

$env:PYTHONPATH = Join-Path $RepoRoot "FULL_CODE\src"
$env:AWS_PROFILE = $AwsProfile
$env:AWS_REGION = $Region

$script = @"
import json
import tempfile
from pathlib import Path
from h3_readmission.cloud_backup import (
    create_sqlite_snapshot,
    restore_sqlite_snapshot,
    upload_snapshot_to_s3,
)

snap = create_sqlite_snapshot(Path(r"$DbPath"), Path(r"$LocalBackupDir"), compress=True)
uploaded = upload_snapshot_to_s3(
    Path(snap["snapshot_path"]),
    bucket="$BucketName",
    sha256=snap["sha256"],
    region="$Region",
)
result = {"snapshot": snap, "s3": uploaded}
if $($VerifyRestore.IsPresent):
    with tempfile.TemporaryDirectory() as tmp:
        restored = restore_sqlite_snapshot(
            Path(snap["snapshot_path"]),
            Path(tmp) / "verified_restore.db",
            expected_sha256=snap["sha256"],
        )
        result["restore_verification"] = restored
print(json.dumps(result, indent=2))
"@

$script | & $PythonExe -
if ($LASTEXITCODE -ne 0) { throw "SQLite S3 backup failed." }
