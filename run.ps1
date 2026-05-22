param(
    [string]$Instruction = "categorize everything and flag anything unusual this month",
    [switch]$NoLLM,
    [switch]$Test
)

if ($Test) {
    Write-Host "=== Running Test Harness ===" -ForegroundColor Cyan
    uv run python tests/test_harness.py
    exit $LASTEXITCODE
}

Write-Host "=== Expense Triage Agent ===" -ForegroundColor Cyan
Write-Host "Instruction: $Instruction"

$extraArgs = @()
if ($NoLLM) { $extraArgs += "--no-llm" }

uv run python main.py --instruction "$Instruction" @extraArgs
