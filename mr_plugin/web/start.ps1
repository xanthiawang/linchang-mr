# 临场 MR+AI：在你自己的 Windows 电脑上运行一个语言模型，让网页能现编故事、现配道具的功能。做的事和 start.sh 一样。
# 用法：在 PowerShell 里运行  irm https://xanthiawang.github.io/linchang-mr/start.ps1 | iex
# build.py 发布时把中文换成 \u 写法，因为旧版 PowerShell 会把下载来的中文读成乱码。
& {
  function T($s) { [regex]::Unescape($s) }
  function Say($s) { Write-Host (T $s) }
  $Page = 'https://xanthiawang.github.io'; $Here = '127.0.0.1:28434'
  function Up { try { (Invoke-RestMethod "http://$Here/api/tags" -TimeoutSec 2).models.name } catch { $null } }
  function FindOllama { $c = Get-Command ollama -ErrorAction SilentlyContinue; if ($c) { return $c.Source }; $p = Join-Path $env:LOCALAPPDATA 'Programs/Ollama/ollama.exe'; if (Test-Path $p) { return $p }; return $null }

  # is this computer strong enough
  $Model = 'qwen3:14b'; $Vram = 0; try { $Vram = ((nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits) | ForEach-Object { [int]$_ } | Measure-Object -Maximum).Maximum } catch { }
  $Ram = [math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB)
  if ($Vram -lt 11500 -and $Ram -lt 15) { Say '这台电脑的内存带不动大模型。不装也能玩，故事从做好的里面挑。'; return }
  if ((Up) -contains $Model) { Say '大模型已经开着了，回到网页就行。'; return }

  # Ollama and the model
  $Ollama = FindOllama
  if ($Vram -lt 11500) { Say '这台电脑跑大模型会比较慢，编一个故事可能要几分钟。' }
  $Store = if ($env:OLLAMA_MODELS) { $env:OLLAMA_MODELS } else { Join-Path $HOME '.ollama/models' }
  if (-not (Test-Path (Join-Path $Store 'manifests/registry.ollama.ai/library/qwen3/14b'))) { Say '开始装。大模型 qwen3:14b 有 9.3 GB，只下这一次。不想装了就按 Control 加 C。' }
  if (-not $Ollama) { Say '先装 Ollama，运行大模型的免费软件，用它官方的安装脚本。' }
  if (-not $Ollama) {
    try { Invoke-RestMethod https://ollama.com/install.ps1 | Invoke-Expression } catch { Write-Host $_ }
    $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User'); $Ollama = FindOllama
    if (-not $Ollama) { Say 'Ollama 没有装上。可以去 https://ollama.com/download 自己下载，装好再运行这一行。'; return }
  }

  # the server, for this page only
  $oldHost = $env:OLLAMA_HOST; $oldOrigins = $env:OLLAMA_ORIGINS; $env:OLLAMA_HOST = $Here; $env:OLLAMA_ORIGINS = $Page; $Server = $null
  try {
    $Server = Start-Process $Ollama -ArgumentList 'serve' -WindowStyle Hidden -PassThru
    for ($n = 0; $n -lt 60; $n++) { try { Invoke-RestMethod "http://$Here/api/version" -TimeoutSec 2 | Out-Null; break } catch { Start-Sleep -Milliseconds 500 } }
    if (-not ((Up) -contains $Model)) { & $Ollama pull $Model }
    if (-not ((Up) -contains $Model)) { Say '模型没有下载完。再运行一次，会接着下。'; return }
    Write-Host ''; Say '好了，大模型开着。'; Say '回到网页 https://xanthiawang.github.io/linchang-mr/ ，它会自己接上。'; Say '玩的时候别关这个窗口。不玩了，按 Control 加 C 或者关掉窗口。'
    Wait-Process -Id $Server.Id
  } finally { if ($Server -and -not $Server.HasExited) { Stop-Process -Id $Server.Id -Force -ErrorAction SilentlyContinue }; $env:OLLAMA_HOST = $oldHost; $env:OLLAMA_ORIGINS = $oldOrigins }
}
