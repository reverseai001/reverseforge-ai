<#
Texturas 2x com o chaiNNer, do comeco ao fim: inventario, lotes (prepare, run, take, clean) e, se pedido, os ZIPs.
Parado no meio, o mesmo comando continua. Nada do jogo e alterado, nenhum modelo e copiado, e so sai do disco o que um lote gravou e ja virou resultado.
Windows PowerShell 5.1 ou mais novo. Sem acentos de proposito: o 5.1 le este arquivo na codificacao do Windows.

  .\scripts\produzir.ps1 -Projeto C:\FF12\projeto -Texturas C:\FF12\texturas -Pacote "D:\...\FFXII_TZA.vbf" -Buscar "**/c1004/**" -SoInventario
  .\scripts\produzir.ps1 -Projeto C:\FF12\projeto -Texturas C:\FF12\texturas -Limite 20 -Lotes 1
  .\scripts\produzir.ps1 -Projeto C:\FF12\projeto -Texturas C:\FF12\texturas -Zips C:\FF12\zips -Titulo "FF12 2x"
#>
param(
  [Parameter(Mandatory=$true)][string]$Projeto,
  [Parameter(Mandatory=$true)][string]$Texturas,   # a pasta das texturas; se ela nao existe, e tirada do pacote
  [int]$Primeiro = 0,                              # so com -Pacote: tira N materiais ja reconhecidos, com todos os mapas
  [string]$Pacote, [string[]]$Buscar,              # so com os dois juntos algo sai do pacote, e so o que foi escolhido
  [ValidateSet("auto","pytorch","tensorrt")][string]$Motor = "auto",  # auto: o mais rapido que "chainner speed" mediu aqui; sem medida, PyTorch
  [string]$Modelo, [string[]]$Onde, [string]$Saida, [string]$ChaiNNer,
  [int]$Limite = 50, [int]$Lotes = 0,              # Lotes 0: ate o fim
  [switch]$Mapas, [switch]$Repetir, [switch]$SoInventario,
  [switch]$SemVisao,                               # nao usa os modelos que olham a imagem, mesmo que estejam prontos
  [string]$Zips, [string]$Titulo = "FF12 2x", [string]$Jogo = "ffxii",
  [string]$Python = "C:\ReverseAI\FF12-Lab\gpu-env\Scripts\python.exe"
)
$ErrorActionPreference = "Stop"
$raiz = Split-Path -Parent $PSScriptRoot
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$env:PYTHONPATH = $raiz; $env:PYTHONUTF8 = "1"
if (-not (Test-Path -LiteralPath $Python)) { throw "Python nao encontrado: $Python. Diga qual com -Python" }
function rf([string[]]$palavras, [switch]$aceitar) {
  $texto = & $Python -m reverseforge.cli @palavras | Out-String; $codigo = $LASTEXITCODE
  try { $r = $texto | ConvertFrom-Json } catch { throw "$($palavras[0..1] -join ' '): $texto" }
  if (-not $aceitar -and ($codigo -ne 0 -or $r.error)) { throw "$($palavras[0..1] -join ' '): $texto" }
  $r
}
$programa = @(); if ($ChaiNNer) { $programa = @("--program", $ChaiNNer) }

if (-not (Test-Path -LiteralPath $Texturas)) {
  if ($Primeiro -and $Pacote) {
    $onde = @(); if ($Buscar) { $onde = @("--find") + $Buscar }
    $i = rf (@("chainner","inventory",$Pacote,"--game",$Jogo,"--first","$Primeiro") + $onde)
    $Buscar = @($i.first_batch.find)
    foreach ($m in $i.first_batch.materials) { Write-Host "$($m.material): $(@($m.maps.PSObject.Properties | ForEach-Object { $_.Name }) -join ', ')" }
    if (-not $Buscar) { throw "Nenhum material conhecido com todos os mapas nesta escolha. Escolha outro lugar com -Buscar" }
  }
  if (-not $Pacote -or -not $Buscar) { throw "A pasta $Texturas nao existe. Diga -Pacote e -Buscar para tirar do jogo so o que voce escolheu" }
  # O que o proprio pacote diz das texturas (tabelas e modelos) e lido uma vez e guardado; depois vale para qualquer pasta tirada dele.
  if (-not $Primeiro) { rf @("chainner","inventory",$Pacote,"--game",$Jogo) | Out-Null }
  Write-Host "Tirando do pacote so o que foi escolhido"
  rf (@("texture-packs","take",$Pacote,"--out",$Texturas,"--find") + $Buscar + @("--authorized")) | Out-Null
}
if (-not (Test-Path -LiteralPath $Projeto)) { rf @("project-init",$Projeto,"--slug","ff12","--title",$Titulo,"--authorized") | Out-Null }
$a = rf @("texture-set","add",$Projeto,$Texturas,"--authorized"); $t = $a.id
rf @("texture-set","scan",$Projeto,$t,"--authorized") | Out-Null
rf @("texture-kinds","sort",$Projeto,$t,"--game",$Jogo) | Out-Null
# Quem olha a imagem so da pistas de material para o que nome, tabelas e pixels deixaram aberto. Nunca diz que mapa e. Cada figura e vista uma vez.
$olhos = @(); if (-not $SemVisao) { $olhos = @((rf @("texture-vision","status")).used_by_itself | Where-Object { $_ }) }
if ($olhos) { rf @("texture-vision","look",$Projeto,$t,"--authorized") | Out-Null; Write-Host "Modelos que olharam: $($olhos -join ', ')" }
elseif (-not $SemVisao) { Write-Host "Nenhum modelo que olha a imagem esta pronto (texture-vision status). Nomes, tabelas e pixels respondem sozinhos" }
# O plano so e escolhido na primeira vez: o que voce mudou depois continua valendo.
if ($a.status -eq "added") { rf @("texture-set","settle",$Projeto,$t,"--scale","2","--model","auto","--goal","remaster") | Out-Null }
if ($SoInventario) {
  $i = rf @("chainner","inventory",$Projeto,$t)
  Write-Host "Conjunto $t : $($i.textures) texturas, $($i.revisar.total) para revisar"
  $i; exit 0
}

$k = @("chainner","go",$Projeto,$t,"--engine",$Motor,"--limit","$Limite") + $programa
if ($Lotes)   { $k += @("--batches","$Lotes") }
if ($Modelo)  { $k += @("--model",$Modelo) }
if ($Onde)    { $k += @("--where") + $Onde }
if ($Saida)   { $k += @("--out",$Saida) }
if ($Mapas)   { $k += "--maps" }
if ($Repetir) { $k += "--retry" }
$r = rf ($k + "--authorized") -aceitar
if ($r.error) { throw "chainner go: $($r.error)" }
Write-Host ""
Write-Host "Estado: $($r.state). Lotes: $($r.batches). Texturas prontas agora: $($r.taken). Segundos: $($r.seconds.all)"
foreach ($x in $r.missing) { Write-Host "FALTA    $($x.path)" }
foreach ($x in $r.refused) { Write-Host "RECUSADA $($x.path): $($x.why)" }
foreach ($x in $r.errors)  { Write-Host "ERRO     $($x.batch) $($x.step): $($x.error) $($x.code)" }
Write-Host "Registro: $($r.record)"
Write-Host "Eventos:  $($r.events)"
if (-not $r.ok) { exit 1 }

if ($Zips -and $r.state -eq "finished") {
  if (Test-Path -LiteralPath $Zips) { throw "A pasta $Zips ja existe. Diga uma nova em -Zips" }
  $z = @("texture-packs","build",$Projeto,$t,"--out",$Zips,"--by","theme","--game",$(if ($Jogo -eq "ffxii") { "ffxii" } else { "none" }),"--title",$Titulo,"--authorized") + $(if ($Pacote) { @("--package",$Pacote) } else { @() })
  $z = rf $z
  $f = @(Get-ChildItem -LiteralPath $Zips -Filter *.zip | ForEach-Object { $_.FullName })
  $c = if ($f.Count -gt 1) { rf (@("texture-packs","check",$f[0],"--more") + $f[1..($f.Count-1)]) } else { rf @("texture-packs","check",$f[0]) }
  foreach ($x in $z.packs) { Write-Host "ZIP $($x.file)" }
  if ($f.Count -gt 1) { Write-Host "Instalam em qualquer ordem: $($c.any_order)" }
}
exit 0
