# \u4e34\u573a MR+AI\uff1a\u5728\u4f60\u81ea\u5df1\u7684 Windows \u7535\u8111\u4e0a\u8fd0\u884c\u4e00\u4e2a\u8bed\u8a00\u6a21\u578b\uff0c\u8ba9\u7f51\u9875\u80fd\u73b0\u7f16\u6545\u4e8b\u3001\u73b0\u914d\u9053\u5177\u7684\u529f\u80fd\u3002\u505a\u7684\u4e8b\u548c start.sh \u4e00\u6837\u3002
# \u7528\u6cd5\uff1a\u5728 PowerShell \u91cc\u8fd0\u884c  irm https://xanthiawang.github.io/linchang-mr/start.ps1 | iex
# build.py \u53d1\u5e03\u65f6\u628a\u4e2d\u6587\u6362\u6210 \u \u5199\u6cd5\uff0c\u56e0\u4e3a\u65e7\u7248 PowerShell \u4f1a\u628a\u4e0b\u8f7d\u6765\u7684\u4e2d\u6587\u8bfb\u6210\u4e71\u7801\u3002
& {
  function T($s) { [regex]::Unescape($s) }
  function Say($s) { Write-Host (T $s) }
  $Page = 'https://xanthiawang.github.io'; $Here = '127.0.0.1:28434'
  function Up { try { (Invoke-RestMethod "http://$Here/api/tags" -TimeoutSec 2).models.name } catch { $null } }
  function FindOllama { $c = Get-Command ollama -ErrorAction SilentlyContinue; if ($c) { return $c.Source }; $p = Join-Path $env:LOCALAPPDATA 'Programs/Ollama/ollama.exe'; if (Test-Path $p) { return $p }; return $null }

  # which model
  $Vram = 0; try { $Vram = [math]::Round(((nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits) | ForEach-Object { [int]$_ } | Measure-Object -Maximum).Maximum / 1024) } catch { }
  $Ram = [math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB); $Slow = $false
  if ($env:LINCHANG_MODEL) { $Model = $env:LINCHANG_MODEL }
  elseif ($Vram -ge 12) { $Model = 'qwen3:14b' }
  elseif ($Vram -ge 8) { $Model = 'qwen3:8b' }
  elseif ($Ram -ge 15) { $Model = 'qwen3:8b'; $Slow = $true }
  else { Say '\u8fd9\u53f0\u7535\u8111\u5e26\u4e0d\u52a8\u5408\u9002\u7684\u6a21\u578b\u3002\u7f51\u9875\u7684\u57fa\u7840\u73a9\u6cd5\u4e0d\u9700\u8981\u6a21\u578b\uff0c\u7167\u6837\u80fd\u73a9\u3002'; return }
  $Size = if ($Model -eq 'qwen3:14b') { '9.3 GB' } elseif ($Model -eq 'qwen3:8b') { '5.2 GB' } else { '?' }
  if ((Up) -match 'qwen3') { Say '\u5927\u6a21\u578b\u5df2\u7ecf\u5f00\u7740\u4e86\u3002\u56de\u5230\u7f51\u9875\uff0c\u70b9\u300c\u63a5\u4e0a\u6211\u7684\u5927\u6a21\u578b\u300d\u3002'; return }

  # Ollama and the model
  $Ollama = FindOllama
  Write-Host ((T '\u8fd9\u53f0\u7535\u8111\uff1a{0} GB \u663e\u5b58\uff0c{1} GB \u5185\u5b58\u3002\u5408\u9002\u7684\u6a21\u578b\uff1a{2}\u3002') -f $Vram, $Ram, $Model)
  if ($Slow) { Say '\u6ca1\u6709\u627e\u5230\u591f\u5927\u7684\u82f1\u4f1f\u8fbe\u663e\u5361\uff0c\u56de\u7b54\u4f1a\u5f88\u6162\u3002' }
  if ($Model -eq 'qwen3:8b') { Say '\u5c0f\u4e00\u53f7\u7684\u6a21\u578b\u7f16\u51fa\u6765\u7684\u6545\u4e8b\u4f1a\u5dee\u4e00\u4e9b\uff0c\u6709\u65f6\u7f16\u4e0d\u6210\uff0c\u7f51\u9875\u4f1a\u6362\u4e00\u4e2a\u505a\u597d\u7684\u3002' }
  $Store = if ($env:OLLAMA_MODELS) { $env:OLLAMA_MODELS } else { Join-Path $HOME '.ollama/models' }
  $Have = Test-Path (Join-Path $Store ('manifests/registry.ollama.ai/library/' + $Model.Replace(':', '/')))
  if (-not $Ollama -or -not $Have) {
    if (-not $Ollama) { Say '\u8981\u88c5\uff1aOllama\uff0c\u8fd0\u884c\u5927\u6a21\u578b\u7684\u514d\u8d39\u8f6f\u4ef6\uff0c\u7528\u5b83\u5b98\u65b9\u7684\u5b89\u88c5\u811a\u672c\u3002' }
    if (-not $Have) { Write-Host ((T '\u8981\u4e0b\u8f7d\uff1a{0}\uff0c{1}\uff0c\u53ea\u4e0b\u4e00\u6b21\u3002') -f $Model, $Size) }
    $a = Read-Host (T '\u7ee7\u7eed\u5c31\u6309\u56de\u8f66\uff0c\u4e0d\u8981\u5c31\u8f93\u5165 n'); if ($a -like 'n*') { Say '\u597d\uff0c\u4ec0\u4e48\u90fd\u6ca1\u6709\u52a8\u3002'; return }
  }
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
    Write-Host ''; Say '\u597d\u4e86\uff0c\u5927\u6a21\u578b\u5f00\u7740\u3002'; Say '\u56de\u5230\u7f51\u9875 https://xanthiawang.github.io/linchang-mr/ \uff0c\u70b9\u300c\u63a5\u4e0a\u6211\u7684\u5927\u6a21\u578b\u300d\uff0c\u6d4f\u89c8\u5668\u95ee\u8981\u4e0d\u8981\u5141\u8bb8\u65f6\u9009\u5141\u8bb8\u3002'; Say '\u73a9\u7684\u65f6\u5019\u522b\u5173\u8fd9\u4e2a\u7a97\u53e3\u3002\u4e0d\u73a9\u4e86\uff0c\u6309 Control \u52a0 C \u6216\u8005\u5173\u6389\u7a97\u53e3\u3002'
    Wait-Process -Id $Server.Id
  } finally { if ($Server -and -not $Server.HasExited) { Stop-Process -Id $Server.Id -Force -ErrorAction SilentlyContinue }; $env:OLLAMA_HOST = $oldHost; $env:OLLAMA_ORIGINS = $oldOrigins }
}
