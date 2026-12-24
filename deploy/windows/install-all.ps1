#Requires -Version 5.1
<#
一体化测试平台 Windows 全自动安装脚本

自动完成：
  1. 检查管理员权限
  2. 通过 winget 安装 Git（如缺失）
  3. 通过 winget 安装 Docker Desktop（如缺失）
  4. 启动并等待 Docker 引擎就绪
  5. 拉取/更新项目代码
  6. 构建并启动平台（内置 SQLite、Playwright Chromium 与迁移数据）
  7. 等待健康检查并打开浏览器
#>
[CmdletBinding()]
param(
  [string]$InstallDir = (Join-Path $env:USERPROFILE 'texttool')
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$RepoUrl = 'https://github.com/mariochi0/texttool.git'
$Branch = 'trae/agent-ZsVLeW'
$AppUrl = 'http://localhost:8080'

function Write-Step {
  param([string]$Message)
  Write-Host ""
  Write-Host ("== " + $Message + " ==") -ForegroundColor Cyan
}

function Write-Info {
  param([string]$Message)
  Write-Host ("   " + $Message)
}

function Test-IsAdmin {
  $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
  $principal = New-Object Security.Principal.WindowsPrincipal($identity)
  return $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Update-SessionPath {
  $machinePath = [Environment]::GetEnvironmentVariable('Path', 'Machine')
  $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
  $env:Path = $machinePath + ';' + $userPath
}

function Ensure-Winget {
  if (Get-Command winget -ErrorAction SilentlyContinue) {
    return
  }
  throw "未找到 winget（Windows 应用安装器）。请先安装或更新 Microsoft App Installer，或手动安装 Git 与 Docker Desktop 后重新运行本脚本。"
}

function Install-WingetPackage {
  param(
    [string]$Id,
    [string]$Name
  )
  Ensure-Winget
  Write-Step ("安装 " + $Name)
  Write-Info "正在通过 winget 安装，请耐心等待，不要关闭窗口..."
  & winget install --id $Id -e --source winget --accept-package-agreements --accept-source-agreements --silent
  $code = $LASTEXITCODE
  Update-SessionPath
  if ($code -ne 0) {
    Write-Info ("winget 返回码: " + $code + "，将继续检查安装是否成功。")
  }
}

function Test-DockerEngine {
  try {
    $null = & docker info 2>$null
    return ($LASTEXITCODE -eq 0)
  } catch {
    return $false
  }
}

function Test-WindowsFeaturesReady {
  try {
    $wsl = Get-WindowsOptionalFeature -Online -FeatureName Microsoft-Windows-Subsystem-Linux -ErrorAction Stop
    $vmp = Get-WindowsOptionalFeature -Online -FeatureName VirtualMachinePlatform -ErrorAction Stop
    return ($wsl.State -eq 'Enabled' -and $vmp.State -eq 'Enabled')
  } catch {
    return $true
  }
}

function Enable-VirtualizationFeatures {
  if (Test-WindowsFeaturesReady) {
    return $false
  }
  Write-Step "启用 WSL 与虚拟机平台 Windows 功能"
  Write-Info "Docker Desktop 需要 WSL 与“虚拟机平台”功能，启用后需要重启电脑才能生效。"
  $dism = Join-Path $env:SystemRoot 'System32\dism.exe'
  & $dism /online /enable-feature /featurename:Microsoft-Windows-Subsystem-Linux /all /norestart | Out-Null
  & $dism /online /enable-feature /featurename:VirtualMachinePlatform /all /norestart | Out-Null
  return $true
}

if (-not (Test-IsAdmin)) {
  Write-Host "需要管理员权限来安装 Docker Desktop。" -ForegroundColor Yellow
  Write-Host "请右键“Windows PowerShell”选择“以管理员身份运行”后再执行安装命令。" -ForegroundColor Yellow
  Read-Host "按回车退出"
  exit 1
}

try {
  Write-Step "检查基础环境"

  if (Enable-VirtualizationFeatures) {
    Write-Host ""
    Write-Host "已启用 WSL 与虚拟机平台功能，请先重启电脑，然后重新执行安装命令。" -ForegroundColor Yellow
    Write-Host "重启后再执行一次相同的安装命令即可继续自动安装。" -ForegroundColor Yellow
    return
  }

  # 1. Git
  if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    Install-WingetPackage -Id 'Git.Git' -Name 'Git'
    if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
      $gitFallback = Join-Path $env:ProgramFiles 'Git\cmd'
      if (Test-Path (Join-Path $gitFallback 'git.exe')) {
        $env:Path = $gitFallback + ';' + $env:Path
      }
    }
  }
  if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    throw "Git 安装未完成，请重启电脑后重新运行本脚本，或手动安装 Git for Windows。"
  }
  $gitVersion = & git --version
  Write-Info ("Git: " + $gitVersion)

  # 2. Docker Desktop
  $dockerDesktop = Join-Path $env:ProgramFiles 'Docker\Docker\Docker Desktop.exe'
  if (-not (Test-Path $dockerDesktop)) {
    Install-WingetPackage -Id 'Docker.DockerDesktop' -Name 'Docker Desktop'
    if (-not (Test-Path $dockerDesktop)) {
      throw "Docker Desktop 安装未完成。若系统提示需要重启，请先重启电脑后重新运行本脚本。"
    }
  }
  $dockerBin = Join-Path $env:ProgramFiles 'Docker\Docker\resources\bin'
  if (Test-Path $dockerBin) {
    if ($env:Path -notlike "*$dockerBin*") {
      $env:Path = $dockerBin + ';' + $env:Path
    }
  }
  if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw "未找到 docker 命令，请重启电脑或重新打开 PowerShell 后再运行本脚本。"
  }

  # 3. Docker 引擎
  if (-not (Test-DockerEngine)) {
    Write-Step "启动 Docker Desktop"
    Start-Process -FilePath $dockerDesktop
    Write-Step "等待 Docker 引擎就绪（首次启动可能需要 1-3 分钟）"
    $ready = $false
    for ($i = 0; $i -lt 120; $i++) {
      if (Test-DockerEngine) {
        $ready = $true
        break
      }
      Start-Sleep -Seconds 3
    }
    if (-not $ready) {
      throw "Docker 引擎尚未就绪。如果是首次安装 Docker Desktop，请先重启电脑，打开 Docker Desktop 等待左下角显示 Running 后，再重新运行本脚本。"
    }
  }
  Write-Info "Docker 引擎已就绪"

  # 4. 下载或更新代码
  if (Test-Path (Join-Path $InstallDir '.git')) {
    Write-Step ("更新代码: " + $InstallDir)
    & git -C $InstallDir fetch origin
    if ($LASTEXITCODE -ne 0) {
      throw "拉取代码失败，请检查网络连接。"
    }
    & git -C $InstallDir checkout $Branch
    if ($LASTEXITCODE -ne 0) {
      throw "切换分支失败。"
    }
    & git -C $InstallDir pull --ff-only origin $Branch
    if ($LASTEXITCODE -ne 0) {
      throw "更新代码失败。"
    }
  } else {
    if (Test-Path $InstallDir) {
      $existing = Get-ChildItem -Force $InstallDir -ErrorAction SilentlyContinue
      if ($existing) {
        throw ("目标目录已存在且不是本项目仓库: " + $InstallDir + "。请先改名或删除该目录后重试。")
      }
    }
    Write-Step ("下载项目代码到: " + $InstallDir)
    $parent = Split-Path -Parent $InstallDir
    if (-not (Test-Path $parent)) {
      New-Item -ItemType Directory -Force -Path $parent | Out-Null
    }
    & git clone -b $Branch $RepoUrl $InstallDir
    if ($LASTEXITCODE -ne 0) {
      throw "下载项目代码失败，请检查网络连接。"
    }
  }

  # 5. 构建并启动
  $deployDir = Join-Path $InstallDir 'deploy'
  Write-Step "构建并启动测试平台"
  Write-Info "首次构建会下载依赖与 Chromium，可能需要几分钟，请勿关闭窗口..."
  Set-Location $deployDir
  & docker compose -f docker-compose.local.yml up --build -d
  if ($LASTEXITCODE -ne 0) {
    throw "Docker Compose 启动失败，请查看上方错误信息。"
  }

  # 6. 等待平台就绪
  Write-Step "等待平台启动完成"
  $healthy = $false
  for ($i = 0; $i -lt 90; $i++) {
    try {
      $response = Invoke-WebRequest -UseBasicParsing -Uri ($AppUrl + '/health') -TimeoutSec 3
      if ($response.StatusCode -eq 200) {
        $healthy = $true
        break
      }
    } catch {
    }
    Start-Sleep -Seconds 2
  }
  if (-not $healthy) {
    throw ("服务启动超时，请查看日志: cd " + $deployDir + " ; docker compose -f docker-compose.local.yml logs --tail=100")
  }

  Write-Step "安装完成"
  Write-Host "  访问地址: http://localhost:8080" -ForegroundColor Green
  Write-Host "  默认账号: admin / Admin12345" -ForegroundColor Green
  Write-Host ("  数据文件: " + (Join-Path $deployDir 'data\preview.db'))
  Write-Host "  停止服务: 双击 deploy\windows\stop.bat"
  Start-Process $AppUrl
} catch {
  Write-Host ""
  Write-Host ("[安装失败] " + $_.Exception.Message) -ForegroundColor Red
  Write-Host "请把上面的错误信息发给我，我会继续帮你处理。" -ForegroundColor Yellow
} finally {
  Write-Host ""
  Read-Host "按回车关闭窗口"
}
