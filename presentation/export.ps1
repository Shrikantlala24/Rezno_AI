param($src,$out)
$p=New-Object -ComObject PowerPoint.Application
$pres=$p.Presentations.Open($src,$true,$false,$false)
$n=$pres.Slides.Count
for($i=1;$i -le $n;$i++){ $pres.Slides.Item($i).Export((Join-Path $out ("s{0:D2}.png" -f $i)),"PNG",1600,1200) }
Write-Output ("exported "+$n)
$pres.Close(); $p.Quit()
