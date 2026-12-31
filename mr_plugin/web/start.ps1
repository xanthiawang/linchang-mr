# 临场 MR+AI：在你自己的 Windows 电脑上运行一个语言模型，让网页能现编故事、现配道具的功能。做的事和 start.sh 一样。
# 用法：在 PowerShell 里运行  irm https://xanthiawang.github.io/linchang-mr/start.ps1 | iex
# build.py 发布时把中文换成 \u 写法，因为旧版 PowerShell 会把下载来的中文读成乱码。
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
  else { Say '这台电脑带不动合适的模型。网页的基础玩法不需要模型，照样能玩。'; return }
  $Size = if ($Model -eq 'qwen3:14b') { '9.3 GB' } elseif ($Model -eq 'qwen3:8b') { '5.2 GB' } else { '?' }
  if ((Up) -match 'qwen3') { Say '大模型已经开着了。回到网页，点「接上我的大模型」。'; return }

  # Ollama and the model
  $Ollama = FindOllama
  Write-Host ((T '这台电脑：{0} GB 显存，{1} GB 内存。合适的模型：{2}。') -f $Vram, $Ram, $Model)
  if ($Slow) { Say '没有找到够大的英伟达显卡，回答会很慢。' }
  if ($Model -eq 'qwen3:8b') { Say '小一号的模型编出来的故事会差一些，有时编不成，网页会换一个做好的。' }
  $Store = if ($env:OLLAMA_MODELS) { $env:OLLAMA_MODELS } else { Join-Path $HOME '.ollama/models' }
  $Have = Test-Path (Join-Path $Store ('manifests/registry.ollama.ai/library/' + $Model.Replace(':', '/')))
  if (-not $Ollama -or -not $Have) {
    if (-not $Ollama) { Say '要装：Ollama，运行大模型的免费软件，用它官方的安装脚本。' }
    if (-not $Have) { Write-Host ((T '要下载：{0}，{1}，只下一次。') -f $Model, $Size) }
    $a = Read-Host (T '继续就按回车，不要就输入 n'); if ($a -like 'n*') { Say '好，什么都没有动。'; return }
  }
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
    Write-Host ''; Say '好了，大模型开着。'; Say '回到网页 https://xanthiawang.github.io/linchang-mr/ ，点「接上我的大模型」，浏览器问要不要允许时选允许。'; Say '玩的时候别关这个窗口。不玩了，按 Control 加 C 或者关掉窗口。'
    Wait-Process -Id $Server.Id
  } finally { if ($Server -and -not $Server.HasExited) { Stop-Process -Id $Server.Id -Force -ErrorAction SilentlyContinue }; $env:OLLAMA_HOST = $oldHost; $env:OLLAMA_ORIGINS = $oldOrigins }
}
