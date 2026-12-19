$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Drawing
$bitmap = New-Object System.Drawing.Bitmap 1280,640
$graphics = [System.Drawing.Graphics]::FromImage($bitmap)
$graphics.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
$graphics.TextRenderingHint = [System.Drawing.Text.TextRenderingHint]::AntiAliasGridFit
function New-Color([string]$hex) {
    return [System.Drawing.ColorTranslator]::FromHtml($hex)
}
function Draw-Line($x1,$y1,$x2,$y2,$color,$width) {
    $pen = New-Object System.Drawing.Pen (New-Color $color),$width
    $graphics.DrawLine($pen,[float]$x1,[float]$y1,[float]$x2,[float]$y2)
    $pen.Dispose()
}
function Draw-Text($text,$x,$y,$size,$color,$family,$style) {
    $font = New-Object System.Drawing.Font $family,$size,([System.Drawing.FontStyle]$style),([System.Drawing.GraphicsUnit]::Pixel)
    $brush = New-Object System.Drawing.SolidBrush (New-Color $color)
    $graphics.DrawString($text,$font,$brush,[float]$x,[float]$y)
    $brush.Dispose()
    $font.Dispose()
}
function Draw-Dot($x,$y,$radius,$color) {
    $brush = New-Object System.Drawing.SolidBrush (New-Color $color)
    $graphics.FillEllipse($brush,[float]($x-$radius),[float]($y-$radius),[float](2*$radius),[float](2*$radius))
    $brush.Dispose()
}
$rect = New-Object System.Drawing.Rectangle 0,0,1280,640
$gradient = New-Object System.Drawing.Drawing2D.LinearGradientBrush $rect,(New-Color '#07111f'),(New-Color '#142c40'),0
$graphics.FillRectangle($gradient,$rect)
$gradient.Dispose()
for ($x=0;$x -lt 1280;$x+=32) { Draw-Line $x 0 $x 640 '#193247' 1 }
for ($y=0;$y -lt 640;$y+=32) { Draw-Line 0 $y 1280 $y '#193247' 1 }
# A symmetric game board with a highlighted route.
function Board-Point($x,$y) { return @((930+($x-$y)*15),(100+($x+$y)*8)) }
for ($i=0;$i -le 16;$i++) {
    $a=Board-Point $i 0; $b=Board-Point $i 16
    Draw-Line $a[0] $a[1] $b[0] $b[1] '#315873' 1
    $a=Board-Point 0 $i; $b=Board-Point 16 $i
    Draw-Line $a[0] $a[1] $b[0] $b[1] '#315873' 1
}
for ($x=1;$x -lt 16;$x++) {
    for ($y=1;$y -lt 16;$y++) {
        if ((($x*17+$y*31+$x*$y)%13) -lt 3) {
            $p=Board-Point $x $y
            Draw-Dot $p[0] $p[1] 3 '#3d738a'
        }
    }
}
$route=@(@(2,13),@(5,13),@(5,10),@(9,10),@(9,6),@(13,6),@(13,3))
for ($i=1;$i -lt $route.Count;$i++) {
    $a=Board-Point $route[$i-1][0] $route[$i-1][1]
    $b=Board-Point $route[$i][0] $route[$i][1]
    Draw-Line $a[0] $a[1] $b[0] $b[1] '#1d6479' 9
    Draw-Line $a[0] $a[1] $b[0] $b[1] '#64e7eb' 3
}
foreach ($p in $route) {
    $a=Board-Point $p[0] $p[1]
    Draw-Dot $a[0] $a[1] 7 '#0c2537'
    Draw-Dot $a[0] $a[1] 4 '#7af4ef'
}
Draw-Line 64 105 112 105 '#65e7e7' 4
Draw-Text 'ZERO DAY  /  ENGINEERING' 64 119 19 '#72e6e6' 'Consolas' 'Bold'
Draw-Text 'ZERO DAY' 58 180 88 '#f2f7fb' 'Segoe UI' 'Bold'
Draw-Text 'CODE CONQUEST' 64 287 40 '#8bd8e7' 'Segoe UI' 'Bold'
Draw-Line 65 366 530 366 '#34556c' 2
Draw-Text 'Fog-aware strategy bot' 64 389 26 '#d5e4ec' 'Segoe UI' 'Regular'
Draw-Text 'PYTHON  /  ROUTING  /  ECONOMY' 64 447 17 '#8faebf' 'Consolas' 'Regular'
Draw-Text 'RESEARCH   /   TESTED RELEASE' 64 566 15 '#71d5d7' 'Consolas' 'Bold'
$path = Join-Path $PSScriptRoot 'social-preview.png'
$bitmap.Save($path,[System.Drawing.Imaging.ImageFormat]::Png)
$graphics.Dispose()
$bitmap.Dispose()

