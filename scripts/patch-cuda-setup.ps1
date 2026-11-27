param(
    [Parameter(Mandatory = $true)]
    [string] $ActionPath
)

$ErrorActionPreference = 'Stop'
$content = Get-Content -LiteralPath $ActionPath -Raw
$original = 'unzip ''*.zip'' -d "C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v12.4"'
$replacement = 'Get-ChildItem -Filter ''*.zip'' -File | ForEach-Object { & ''C:\Program Files\7-Zip\7z.exe'' x -y $_.FullName ''-oC:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v12.4''; if ($LASTEXITCODE -ne 0) { throw ''CUDA archive extraction failed'' } }'
$first = $content.IndexOf($original, [StringComparison]::Ordinal)
if ($first -lt 0 -or $content.IndexOf($original, $first + $original.Length, [StringComparison]::Ordinal) -ge 0) {
    throw 'Expected exactly one CUDA 12.4 archive extraction command in the upstream action.'
}
$content = $content.Replace($original, $replacement)
Set-Content -LiteralPath $ActionPath -Value $content -NoNewline -Encoding utf8
