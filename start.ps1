# \u4e34\u573a MR+AI\uff1a\u5728\u4f60\u81ea\u5df1\u7684 Windows \u7535\u8111\u4e0a\u8fd0\u884c\u4e00\u4e2a\u8bed\u8a00\u6a21\u578b\uff0c\u8ba9\u7f51\u9875\u80fd\u73b0\u7f16\u6545\u4e8b\u3001\u73b0\u914d\u9053\u5177\u7684\u529f\u80fd\u3002\u505a\u7684\u4e8b\u548c start.sh \u4e00\u6837\u3002
# \u7528\u6cd5\uff1a\u5728 PowerShell \u91cc\u8fd0\u884c  irm https://xanthiawang.github.io/linchang-mr/start.ps1 | iex
# build.py \u53d1\u5e03\u65f6\u628a\u4e2d\u6587\u6362\u6210 \u \u5199\u6cd5\uff0c\u56e0\u4e3a\u65e7\u7248 PowerShell \u4f1a\u628a\u4e0b\u8f7d\u6765\u7684\u4e2d\u6587\u8bfb\u6210\u4e71\u7801\u3002
& {
  function T($s) { [regex]::Unescape($s) }
  function Say($s) { Write-Host (T $s) }
  $Page = 'https://xanthiawang.github.io'; $Here = '127.0.0.1:28434'
  function Up { try { (Invoke-RestMethod "http://$Here/api/tags" -TimeoutSec 2).models.name } catch { $null } }
  function FindOllama { $c = Get-Command ollama -ErrorAction SilentlyContinue; if ($c) { return $c.Source }; $p = Join-Path $env:LOCALAPPDATA 'Programs/Ollama/ollama.exe'; if (Test-Path $p) { return $p }; return $null }

  # is this computer strong enough
  $Model = 'qwen3:14b'; $Vram = 0; try { $Vram = ((nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits) | ForEach-Object { [int]$_ } | Measure-Object -Maximum).Maximum } catch { }
  $Ram = [math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB)
  if ($Vram -lt 11500 -and $Ram -lt 15) { Say '\u8fd9\u53f0\u7535\u8111\u7684\u5185\u5b58\u5e26\u4e0d\u52a8\u5927\u6a21\u578b\u3002\u4e0d\u88c5\u4e5f\u80fd\u73a9\uff0c\u6545\u4e8b\u4ece\u505a\u597d\u7684\u91cc\u9762\u6311\u3002'; return }
  if ((Up) -contains $Model) { Say '\u5927\u6a21\u578b\u5df2\u7ecf\u5f00\u7740\u4e86\uff0c\u56de\u5230\u7f51\u9875\u5c31\u884c\u3002'; return }

  # Ollama and the model
  $Ollama = FindOllama
  if ($Vram -lt 11500) { Say '\u8fd9\u53f0\u7535\u8111\u8dd1\u5927\u6a21\u578b\u4f1a\u6bd4\u8f83\u6162\uff0c\u7f16\u4e00\u4e2a\u6545\u4e8b\u53ef\u80fd\u8981\u51e0\u5206\u949f\u3002' }
  $Store = if ($env:OLLAMA_MODELS) { $env:OLLAMA_MODELS } else { Join-Path $HOME '.ollama/models' }
  if (-not (Test-Path (Join-Path $Store 'manifests/registry.ollama.ai/library/qwen3/14b'))) { Say '\u5f00\u59cb\u88c5\u3002\u5927\u6a21\u578b qwen3:14b \u6709 9.3 GB\uff0c\u53ea\u4e0b\u8fd9\u4e00\u6b21\u3002\u4e0d\u60f3\u88c5\u4e86\u5c31\u6309 Control \u52a0 C\u3002' }
  if (-not $Ollama) { Say '\u5148\u88c5 Ollama\uff0c\u8fd0\u884c\u5927\u6a21\u578b\u7684\u514d\u8d39\u8f6f\u4ef6\uff0c\u7528\u5b83\u5b98\u65b9\u7684\u5b89\u88c5\u811a\u672c\u3002' }
  if (-not $Ollama) {
    try { Invoke-RestMethod https://ollama.com/install.ps1 | Invoke-Expression } catch { Write-Host $_ }
    $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User'); $Ollama = FindOllama
    if (-not $Ollama) { Say 'Ollama \u6ca1\u6709\u88c5\u4e0a\u3002\u53ef\u4ee5\u53bb https://ollama.com/download \u81ea\u5df1\u4e0b\u8f7d\uff0c\u88c5\u597d\u518d\u8fd0\u884c\u8fd9\u4e00\u884c\u3002'; return }
  }

  # the server, for this page only
  $oldHost = $env:OLLAMA_HOST; $oldOrigins = $env:OLLAMA_ORIGINS; $env:OLLAMA_HOST = $Here; $env:OLLAMA_ORIGINS = $Page; $Server = $null
  try {
    $Server = Start-Process $Ollama -ArgumentList 'serve' -WindowStyle Hidden -PassThru
    for ($n = 0; $n -lt 60; $n++) { try { Invoke-RestMethod "http://$Here/api/version" -TimeoutSec 2 | Out-Null; break } catch { Start-Sleep -Milliseconds 500 } }
    if (-not ((Up) -contains $Model)) { & $Ollama pull $Model }
    if (-not ((Up) -contains $Model)) { Say '\u6a21\u578b\u6ca1\u6709\u4e0b\u8f7d\u5b8c\u3002\u518d\u8fd0\u884c\u4e00\u6b21\uff0c\u4f1a\u63a5\u7740\u4e0b\u3002'; return }
    Write-Host ''; Say '\u597d\u4e86\uff0c\u5927\u6a21\u578b\u5f00\u7740\u3002'; Say '\u56de\u5230\u7f51\u9875 https://xanthiawang.github.io/linchang-mr/ \uff0c\u5b83\u4f1a\u81ea\u5df1\u63a5\u4e0a\u3002'; Say '\u73a9\u7684\u65f6\u5019\u522b\u5173\u8fd9\u4e2a\u7a97\u53e3\u3002\u4e0d\u73a9\u4e86\uff0c\u6309 Control \u52a0 C \u6216\u8005\u5173\u6389\u7a97\u53e3\u3002'
    Wait-Process -Id $Server.Id
  } finally { if ($Server -and -not $Server.HasExited) { Stop-Process -Id $Server.Id -Force -ErrorAction SilentlyContinue }; $env:OLLAMA_HOST = $oldHost; $env:OLLAMA_ORIGINS = $oldOrigins }
}
