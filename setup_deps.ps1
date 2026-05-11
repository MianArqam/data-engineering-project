$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$depsDir = "$PSScriptRoot\.local_deps"

if (-not (Test-Path $depsDir)) {
    New-Item -ItemType Directory -Path $depsDir | Out-Null
}

Write-Host "Downloading OpenJDK 17..."
$javaUrl = "https://aka.ms/download-jdk/microsoft-jdk-17.0.12-windows-x64.zip"
$javaZip = "$depsDir\java.zip"
if (-not (Test-Path $javaZip)) {
    Invoke-WebRequest -Uri $javaUrl -OutFile $javaZip
}

if (-not (Test-Path "$depsDir\java")) {
    Write-Host "Extracting OpenJDK 17..."
    Expand-Archive -Path $javaZip -DestinationPath "$depsDir\java_tmp" -Force
    $jdkFolder = Get-ChildItem "$depsDir\java_tmp" | Select-Object -First 1
    Move-Item -Path $jdkFolder.FullName -Destination "$depsDir\java"
    Remove-Item -Path "$depsDir\java_tmp" -Recurse -Force
}

Write-Host "Downloading Apache Spark 3.5.4..."
$sparkUrl = "https://archive.apache.org/dist/spark/spark-3.5.4/spark-3.5.4-bin-hadoop3.tgz"
$sparkTgz = "$depsDir\spark.tgz"
if (-not (Test-Path $sparkTgz)) {
    Invoke-WebRequest -Uri $sparkUrl -OutFile $sparkTgz
}

if (-not (Test-Path "$depsDir\spark")) {
    Write-Host "Extracting Apache Spark..."
    $sparkTmp = "$depsDir\spark_tmp"
    New-Item -ItemType Directory -Path $sparkTmp -Force | Out-Null
    tar -xf $sparkTgz -C $sparkTmp
    $sparkFolder = Get-ChildItem $sparkTmp | Select-Object -First 1
    Move-Item -Path $sparkFolder.FullName -Destination "$depsDir\spark"
    Remove-Item -Path $sparkTmp -Recurse -Force
}

Write-Host "Downloading PostgreSQL JDBC Driver..."
$jdbcUrl = "https://jdbc.postgresql.org/download/postgresql-42.7.4.jar"
$jdbcJar = "$depsDir\postgresql-42.7.4.jar"
if (-not (Test-Path $jdbcJar)) {
    Invoke-WebRequest -Uri $jdbcUrl -OutFile $jdbcJar
}

$sparkJars = "$depsDir\spark\jars"
if (Test-Path $sparkJars) {
    Copy-Item $jdbcJar -Destination "$sparkJars\" -Force
}

Write-Host "Setting up Hadoop Winutils..."
$hadoopBinDir = "$depsDir\hadoop\bin"
if (-not (Test-Path $hadoopBinDir)) {
    New-Item -ItemType Directory -Path $hadoopBinDir -Force | Out-Null
}

$winutilsUrl = "https://github.com/cdarlint/winutils/raw/master/hadoop-3.3.0/bin/winutils.exe"
$winutilsPath = "$hadoopBinDir\winutils.exe"
if (-not (Test-Path $winutilsPath)) {
    Write-Host "Downloading winutils.exe..."
    Invoke-WebRequest -Uri $winutilsUrl -OutFile $winutilsPath
}

$hadoopDllUrl = "https://github.com/cdarlint/winutils/raw/master/hadoop-3.3.0/bin/hadoop.dll"
$hadoopDllPath = "$hadoopBinDir\hadoop.dll"
if (-not (Test-Path $hadoopDllPath)) {
    Write-Host "Downloading hadoop.dll..."
    Invoke-WebRequest -Uri $hadoopDllUrl -OutFile $hadoopDllPath
}

Write-Host "Dependencies downloaded and extracted successfully."
