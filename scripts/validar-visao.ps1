<#
Mede o reconhecimento de texturas no seu jogo, com e sem os modelos que olham a imagem. Nao produz texturas, nao altera o jogo e so copia para o disco as poucas figuras que voce vai rotular.
Parado no meio, o mesmo comando continua. Sao duas rodadas: a primeira prepara tudo e termina com duas tabelas para voce preencher; a segunda, com o mesmo comando, mede.
Windows PowerShell 5.1 ou mais novo. Sem acentos de proposito: o 5.1 le este arquivo na codificacao do Windows.

  .\scripts\validar-visao.ps1 -Projeto C:\FF12\visao -Pacote "D:\...\FFXII_TZA.vbf" -Saida C:\FF12\validacao -Instalar
  (preencha amostra\rotular.csv e folhas\rotular.csv em C:\FF12\validacao, e repita o mesmo comando)
  Opcoes:  -Qwen 4b     pergunta ao Qwen3-VL so o que sobrar sem resposta (mais 3 GB)
           -Dinov3      compara tambem com o DINOv3. So use se voce leu e aceita a licenca da Meta
#>
param(
  [Parameter(Mandatory=$true)][string]$Projeto,
  [Parameter(Mandatory=$true)][string]$Pacote,
  [Parameter(Mandatory=$true)][string]$Saida,
  [string]$Jogo = "ffxii",
  [int]$Amostra = 200,                       # figuras que medem. Nada aprende com elas
  [int]$Folhas = 60,                         # figuras que ensinam: as que representam mais texturas
  [string]$Modelo = "dinov2-small",
  [switch]$Instalar,                         # deixa baixar o que falta (DINOv2 small: 88 MB)
  [switch]$Dinov3,
  [ValidateSet("","4b","8b")][string]$Qwen = "", [int]$Perguntas = 300,
  [string]$Python = "C:\ReverseAI\FF12-Lab\gpu-env\Scripts\python.exe"
)
$ErrorActionPreference = "Stop"
$raiz = Split-Path -Parent $PSScriptRoot
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$env:PYTHONPATH = $raiz; $env:PYTHONUTF8 = "1"
if (-not (Test-Path -LiteralPath $Python)) { throw "Python nao encontrado: $Python. Diga qual com -Python" }
if (-not (Test-Path -LiteralPath $Pacote)) { throw "Pacote nao encontrado: $Pacote" }
New-Item -ItemType Directory -Force -Path $Saida | Out-Null
function rf([string[]]$palavras, [string]$guardar) {
  $texto = & $Python -m reverseforge.cli @palavras | Out-String; $codigo = $LASTEXITCODE
  try { $r = $texto | ConvertFrom-Json } catch { throw "$($palavras[0..1] -join ' '): $texto" }
  if ($codigo -ne 0 -or $r.error) { throw "$($palavras[0..1] -join ' '): $texto" }
  if ($guardar) { [IO.File]::WriteAllText((Join-Path $Saida $guardar), $texto, (New-Object Text.UTF8Encoding $false)) }
  $r
}
function feito([string]$nome) { Test-Path -LiteralPath (Join-Path $Saida $nome) }
function passo([string]$texto) { Write-Host ""; Write-Host "== $texto" }
# Linhas com alguma resposta, sem contar o cabecalho nem as colunas numero e folha.
function respondidas([string]$tabela) { @(Get-Content -LiteralPath $tabela | Select-Object -Skip 1 | Where-Object { (($_ -split "[;,`t]" | Select-Object -Skip 2) -join "").Trim() }).Count }

passo "O que esta pronto"
$e = rf @("texture-vision","status") "1-estado.json"
$querer = @($Modelo); if ($Dinov3) { $querer += "dinov3-small" }
foreach ($m in $querer) {
  $p = $e.providers | Where-Object { $_.id -eq $m }
  if (-not $p) { throw "Modelo desconhecido: $m" }
  if ($p.packages_missing) { throw "$m precisa destes pacotes neste Python: $($p.packages_missing -join ', ')" }
  if (-not $p.here) {
    if (-not $Instalar) { throw "$m nao esta neste computador ($([math]::Round($p.bytes/1MB)) MB, $($p.license)). Repita com -Instalar para baixar" }
    Write-Host "Baixando $m ($([math]::Round($p.bytes/1MB)) MB, $($p.license))"
    $k = @("texture-vision","get",$m,"--authorized"); if ($m -like "dinov3*") { $k += "--accept-license" }
    rf $k | Out-Null
  } else { Write-Host "$m esta aqui" }
}
if ($Qwen) {
  $q = $e.with_words.models | Where-Object { $_.id -eq "qwen3-vl-$Qwen" }
  if (-not $q.here -or -not $e.with_words.program.here) {
    if (-not $Instalar) { throw "O Qwen3-VL $Qwen nao esta neste computador ($([math]::Round($q.bytes/1MB)) MB, Apache-2.0). Repita com -Instalar para baixar" }
    Write-Host "Baixando o Qwen3-VL $Qwen e o llama.cpp"; rf @("texture-vision","get","qwen3-vl-$Qwen","--authorized") | Out-Null
  }
}
if (-not (Test-Path -LiteralPath $Projeto)) { rf @("project-init",$Projeto,"--slug","visao","--title","Validacao do reconhecimento","--authorized") | Out-Null }

if (-not (feito "2-antes.json")) { passo "Inventario so com nomes, tabelas e modelos do jogo"; rf @("chainner","inventory",$Pacote,"--game",$Jogo) "2-antes.json" | Out-Null }
$medir = Join-Path $Saida "amostra"; $ensinar = Join-Path $Saida "folhas"
if (-not (feito "3-amostra.json")) {
  if (Test-Path -LiteralPath $medir) { throw "A pasta $medir ficou pela metade. Olhe o que ha nela, apague-a e repita" }
  passo "Amostra que mede: $Amostra texturas, separadas antes de qualquer aprendizado"; rf @("texture-sample","draw",$Projeto,$Pacote,"--out",$medir,"--game",$Jogo,"--count","$Amostra","--authorized") "3-amostra.json" | Out-Null
}
# Sem marca de feito: o que ja foi visto nao e visto de novo, e o que ficou pela metade continua.
passo "O modelo olha as texturas que podem ser cor, direto do pacote"
$v = rf (@("texture-vision","look",$Pacote,"--game",$Jogo,"--eye") + $querer + @("--authorized")) "4-olhar.json"
foreach ($x in $v.eyes) { if ($x.pictures) { Write-Host "$($x.eye): $($x.pictures) figuras, $($x.pictures_per_second) por segundo em $($x.device), lote $($x.batch), pico de $($x.card_memory_peak_mb) MB na placa" } else { Write-Host "$($x.eye): tudo ja visto" } }
if (-not (feito "5-depois.json")) { passo "Inventario com o que foi visto"; rf @("chainner","inventory",$Pacote,"--game",$Jogo,"--csv",(Join-Path $Saida "inventario-visao.csv")) "5-depois.json" | Out-Null }
if (-not (feito "6-folhas.json")) {
  if (Test-Path -LiteralPath $ensinar) { throw "A pasta $ensinar ficou pela metade. Olhe o que ha nela, apague-a e repita" }
  passo "As $Folhas figuras que representam mais texturas"
  $f = rf @("texture-vision","pick",$Pacote,"--project",$Projeto,"--out",$ensinar,"--game",$Jogo,"--count","$Folhas","--authorized") "6-folhas.json"
  Write-Host "$($f.chosen_from.chosen) figuras representam $($f.chosen_from.pictures_they_stand_for) de $($f.chosen_from.textures_open) texturas sem resposta"
}
$t1 = Join-Path $medir "rotular.csv"; $t2 = Join-Path $ensinar "rotular.csv"
if (-not (respondidas $t1)) {
  Write-Host ""; Write-Host "FALTA VOCE. Preencha com as palavras de palavras.txt, olhando as figuras da pasta folhas de cada uma:"
  Write-Host "  MEDE    $t1"; Write-Host "  ENSINA  $t2   (opcional, mas e o que aumenta a cobertura)"
  Write-Host "Uma linha vazia nao conta. Se a figura nao permite saber, escreva: nao sei"; Write-Host "Depois repita o mesmo comando."; exit 0
}
if (-not (feito "7-medida.json")) { passo "Precisao antes de ensinar"; rf @("texture-sample","score",$medir) "7-medida.json" | Out-Null }
if ((Test-Path -LiteralPath $t2) -and (respondidas $t2) -and -not (feito "8-ensinar.json")) { passo "O que voce disse vale para as figuras iguais"; rf @("texture-vision","teach",$ensinar,"--package",$Pacote,"--authorized") "8-ensinar.json" | Out-Null }
if ($Dinov3 -and (feito "8-ensinar.json") -and -not (feito "9-dinov3.json")) {
  passo "Os dois modelos nas mesmas figuras, cada um sozinho. O DINOv3 so responde com o que voce ensinou"
  rf @("texture-sample","score",$medir,"--again","--eye",$Modelo) "9-dinov2.json" | Out-Null; rf @("texture-sample","score",$medir,"--again","--eye","dinov3-small") "9-dinov3.json" | Out-Null
}
if ($Qwen -and -not (feito "10-qwen.json")) {
  passo "O Qwen3-VL ve so o que sobrou, e a amostra para ser medido"
  $s = (Get-Content -Raw -LiteralPath (Join-Path $Saida "3-amostra.json") | ConvertFrom-Json).set
  rf @("texture-vision","ask",$Projeto,$s,"--model","qwen3-vl-$Qwen","--count","$Amostra","--authorized") "10-qwen-amostra.json" | Out-Null
  rf @("texture-vision","ask",$Pacote,"--game",$Jogo,"--model","qwen3-vl-$Qwen","--count","$Perguntas","--authorized") "10-qwen.json" | Out-Null
}
passo "Precisao agora, na mesma amostra, que nao ensinou nada"
$r = rf @("texture-sample","score",$medir,"--again") "11-final.json"
rf @("chainner","inventory",$Pacote,"--game",$Jogo) "12-inventario.json" | Out-Null
function linha($nome,$x) { foreach ($a in "map","stuff","object") { $y = $x.$a; Write-Host ("{0,-28} {1,-7} cobertura {2,5}%  precisao {3,5}%  entre {4}  ({5} rotuladas)" -f $nome,$a,$y.coverage_percent,$y.precision.percent,($y.precision.between -join " e "),$y.precision.of) } }
linha "so nomes e pacote" $r.names_and_package; linha "com pixels" $r.with_pixels; linha "com modelos que olham" $r.with_models_that_look
if ($q = $r.suggestions_of_a_model_with_words) { foreach ($a in "stuff","object") { if ($q.$a) { Write-Host "Qwen3-VL, so sugestoes  $a  $($q.$a.right) certas de $($q.$a.of)" } } }
Write-Host "Mapas que iriam por engano para um modelo de cor: $(@($r.safety.and_are_no_color).Count) de $($r.safety.go_to_a_color_model)   (precisa ser 0)"
Write-Host "Tudo esta em $Saida. Os arquivos .json so tem numeros, menos 2-antes, 5-depois, 6-folhas e 12-inventario, que citam nomes do jogo."
exit 0
