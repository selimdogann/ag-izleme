# Hazırlanan klasörü, birimin göreceği gibi salt okunur ağ paylaşımından ve Python olmadan dener.
param([string]$Paket, [string]$Ekran)
$ErrorActionPreference = 'Stop'
$env:PATH = 'C:\Windows\System32;C:\Windows;C:\Windows\System32\WindowsPowerShell\v1.0'
Get-ChildItem Env: | Where-Object Name -like 'PYTHON*' | Remove-Item
if (Get-Command python, py -ErrorAction SilentlyContinue | Where-Object Source -notlike 'C:\Windows\*') { throw 'Python hâlâ görünüyor' }

function Goruntu($ad) {
  Add-Type -AssemblyName System.Windows.Forms, System.Drawing
  $e = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
  $b = New-Object System.Drawing.Bitmap $e.Width, $e.Height
  [System.Drawing.Graphics]::FromImage($b).CopyFromScreen(0, 0, 0, 0, $b.Size)
  $b.Save((Join-Path $Ekran "$ad.png"))
}
function Baslat($yol) {
  $b = New-Object System.Diagnostics.ProcessStartInfo $yol
  $b.UseShellExecute = $false
  $b.WorkingDirectory = Split-Path $yol
  [System.Diagnostics.Process]::Start($b)
}
function Bekle($ne, $sn, [scriptblock]$kosul) {
  foreach ($i in 1..$sn) { try { if (& $kosul) { "TAMAM  $ne ($i sn)"; return } } catch {}; Start-Sleep 1 }
  Goruntu 'hata'
  Get-ChildItem "$env:LOCALAPPDATA\AgIzleme" -Recurse -Filter izleme.log | Get-Content
  throw "OLMADI  $ne"
}
function Durum { Invoke-RestMethod "$script:adres/api/durum" -TimeoutSec 5 }
function Yaz-Config($cihazlar) {
  [IO.File]::WriteAllText('C:\Ağ İzleme\config.ini', "[Ayarlar]`r`nping_araligi_saniye = 5`r`nbildirim_esigi_dakika = 0`r`n[Cihazlar]`r`n$cihazlar`r`n")
}

Copy-Item -Recurse $Paket 'C:\Ağ İzleme'
'Klasördeki dosyalar:'; Get-ChildItem 'C:\Ağ İzleme' | ForEach-Object { "  $($_.Name)  $([math]::Round($_.Length / 1MB, 1)) MB" }
Yaz-Config "Acil;;127.0.0.1;evet`r`nMorfoloji;;192.0.2.1;evet`r`nDekanlık;;127.0.0.3;hayır"
New-SmbShare -Name AgIzleme -Path 'C:\Ağ İzleme' -ReadAccess "$env:COMPUTERNAME\$env:USERNAME" | Out-Null
try { Set-Content '\\localhost\AgIzleme\deneme.txt' x; throw 'yazildi' } catch { if ("$_" -eq 'yazildi') { throw 'Paylaşım salt okunur değil' } }

$p = Baslat '\\localhost\AgIzleme\AgIzleme.exe'
Bekle 'Ekran açıldı' 60 { $script:adres = Get-Content "$env:LOCALAPPDATA\AgIzleme\*\adres.txt"; (Durum).config_var }
Bekle 'Acil çalışıyor, Morfoloji çalışmıyor' 60 { $d = (Durum).binalar; $d.Count -eq 2 -and $d[0].cihazlar[0].durum -eq 'calisiyor' -and $d[1].cihazlar[0].durum -eq 'calismiyor' }
Bekle 'Pencere göründü' 40 { Get-Process msedge, chrome -ErrorAction SilentlyContinue | Where-Object MainWindowTitle -like '*ağ durumu*' }
Start-Sleep 4; Goruntu '1-ekran'

if (-not (Durum).kisayol_eklenebilir) { throw 'Kısayol düğmesi görünmeliydi' }
Invoke-WebRequest "$adres/api/kisayol" -Method Post -Headers @{ 'X-Ag-Izleme' = '1' } | Out-Null
$lnk = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Ağ İzleme.lnk'
if (-not (Test-Path $lnk)) { throw 'Kısayol masaüstünde yok' }
# WScript.Shell Türkçe dosya adını açamayabilir, düz adla kopyası okunur.
Copy-Item $lnk "$env:TEMP\k.lnk"
$hedef = (New-Object -ComObject WScript.Shell).CreateShortcut("$env:TEMP\k.lnk").TargetPath
if ($hedef -ne '\\localhost\AgIzleme\AgIzleme.exe') { throw "Kısayol yanlış yeri gösteriyor: $hedef" }
if ((Durum).kisayol_eklenebilir) { throw 'Kısayol düğmesi kaybolmalıydı' }
"TAMAM  Kısayol: $hedef"

Yaz-Config "Acil;;127.0.0.1;evet`r`nDekanlık;;127.0.0.3;evet`r`nMorfoloji;;192.0.2.1;hayır"
Bekle 'Config değişince ekran güncellendi' 30 { ((Durum).binalar.ad -join ',') -eq 'Acil,Dekanlık' }

$ikinci = Baslat '\\localhost\AgIzleme\AgIzleme.exe'
Bekle 'İkinci tıklama ikinci izleme başlatmadı' 40 { $ikinci.HasExited }
if ($p.HasExited) { throw 'İlk ekran kapanmamalıydı' }

# Asıl gün: ağ gidince ortak klasör de gider, ekran çalışmaya devam etmeli.
Remove-SmbShare -Name AgIzleme -Force
Get-SmbSession | Close-SmbSession -Force
if (Test-Path '\\localhost\AgIzleme\AgIzleme.exe') { throw 'Paylaşım kapanmadı' }
$once = (Durum).son_tur
Start-Sleep 25
$sonra = (Durum).son_tur
if ($p.HasExited -or $sonra -lt $once + 15) { Goruntu 'hata'; throw "Ortak klasör gidince izleme durdu ($once, $sonra)" }
'TAMAM  Ortak klasör gidince izleme sürdü'
Goruntu '2-ortak-klasor-yok'

Get-Process msedge, chrome -ErrorAction SilentlyContinue | Where-Object MainWindowTitle | ForEach-Object { $_.CloseMainWindow() | Out-Null; Start-Sleep 1; $_.Refresh(); if (-not $_.HasExited) { $_.CloseMainWindow() | Out-Null } }
Bekle 'Pencere kapanınca program kapandı' 200 { $p.HasExited }
Get-ChildItem "$env:LOCALAPPDATA\AgIzleme" -Recurse -Filter izleme.log | Get-Content

$a = Baslat 'C:\Ağ İzleme\Ayarlar.exe'
Bekle 'Ayar programı açıldı' 40 { Get-Process Ayarlar | Where-Object MainWindowTitle -eq 'Ağ İzleme Ayarları' }
Start-Sleep 2; Goruntu '3-ayarlar'
Get-Process Ayarlar | Where-Object MainWindowTitle | ForEach-Object { $_.CloseMainWindow() | Out-Null }
Bekle 'Ayar programı kapandı' 20 { $a.HasExited }
