# Rasterize the shared vector art and its review images using Windows Presentation Foundation.
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName WindowsBase, PresentationCore

$package = Join-Path $PSScriptRoot '../../platform/unity/com.dropshot.art'
$source = Join-Path $package 'art-src~/UI'
$resource = Join-Path $package 'Runtime/Resources/DropShot/UI'
$previews = Join-Path $package 'art-src~/previews'
$icons = 'speed', 'frequency', 'spin', 'aim', 'play', 'stop', 'home', 'language', 'machine', 'battery', 'arm', 'warning'

function Get-Brush($color) {
    if ($color -ne 'none') {
        $rgb = [System.Windows.Media.ColorConverter]::ConvertFromString($color)
        [System.Windows.Media.SolidColorBrush]::new($rgb)
    }
}

function Write-Vector($context, $node, $fill) {
    if ($node.HasAttribute('fill')) {
        $fill = $node.GetAttribute('fill')
    }

    $transformed = $node.HasAttribute('transform')
    if ($transformed) {
        $transform = $node.GetAttribute('transform')
        if ($transform -notmatch '^matrix\(([^)]+)\)$') {
            throw "Only explicit SVG matrix transforms are supported. Found $transform"
        }
        $matrix = [System.Windows.Media.Matrix]::Parse(($Matches[1] -replace ' +', ','))
        $context.PushTransform([System.Windows.Media.MatrixTransform]::new($matrix))
    }

    switch ($node.LocalName) {
        { $_ -in 'svg', 'g' } {
            foreach ($child in $node.ChildNodes) {
                if ($child -is [System.Xml.XmlElement]) {
                    Write-Vector $context $child $fill
                }
            }
        }
        'path' {
            $pen = $null
            if ($node.HasAttribute('stroke')) {
                $pen = [System.Windows.Media.Pen]::new((Get-Brush ($node.GetAttribute('stroke'))), [double]$node.GetAttribute('stroke-width'))
                $pen.LineJoin = 'Round'
                $pen.StartLineCap = 'Round'
                $pen.EndLineCap = 'Round'
            }
            $geometry = [System.Windows.Media.Geometry]::Parse(('F0 ' + $node.GetAttribute('d')))
            $context.DrawGeometry((Get-Brush $fill), $pen, $geometry)
        }
        default { throw "Unsupported SVG element $($node.LocalName)" }
    }

    if ($transformed) {
        $context.Pop()
    }
}

function Save-Png($visual, $path, $width, $height) {
    $bitmap = [System.Windows.Media.Imaging.RenderTargetBitmap]::new($width, $height, 96, 96, [System.Windows.Media.PixelFormats]::Pbgra32)
    $bitmap.Render($visual)
    $encoder = [System.Windows.Media.Imaging.PngBitmapEncoder]::new()
    $metadata = [System.Windows.Media.Imaging.BitmapMetadata]::new('png')
    $metadata.SetQuery('/sRGB/RenderingIntent', [byte]0)
    $encoder.Frames.Add([System.Windows.Media.Imaging.BitmapFrame]::Create($bitmap, $null, $metadata, $null))
    $stream = [System.IO.File]::Create([System.IO.Path]::GetFullPath($path))
    try {
        $encoder.Save($stream)
    } finally {
        $stream.Dispose()
    }
}

function Draw-Box($context, $color, $x, $y, $width, $height, $radius) {
    $context.DrawRoundedRectangle((Get-Brush $color), $null, [System.Windows.Rect]::new($x, $y, $width, $height), $radius, $radius)
}

function Draw-Art($context, $name, $x, $y, $scale) {
    [xml]$svg = Get-Content -Raw -LiteralPath (Join-Path $source "$name.svg")
    $matrix = [System.Windows.Media.Matrix]::new($scale, 0, 0, $scale, $x, $y)
    $context.PushTransform([System.Windows.Media.MatrixTransform]::new($matrix))
    Write-Vector $context $svg.DocumentElement '#000000'
    $context.Pop()
}

[void][System.IO.Directory]::CreateDirectory((Join-Path $resource 'Icons'))
[void][System.IO.Directory]::CreateDirectory($previews)

foreach ($name in @('Logo', 'AppIcon') + @($icons | ForEach-Object { "Icons/$_" })) {
    $width = 128
    $height = 128
    if ($name -eq 'Logo') {
        $width = 1024
        $height = 512
    } elseif ($name -eq 'AppIcon') {
        $width = 512
        $height = 512
    }
    $visual = [System.Windows.Media.DrawingVisual]::new()
    $context = $visual.RenderOpen()
    Draw-Art $context $name 0 0 1
    $context.Close()
    Save-Png $visual (Join-Path $resource "$name.png") $width $height
}

$visual = [System.Windows.Media.DrawingVisual]::new()
$context = $visual.RenderOpen()
Draw-Box $context '#0B0F14' 0 0 512 256 0
Draw-Art $context 'Logo' 0 0 0.5
$context.Close()
Save-Png $visual (Join-Path $previews 'Logo.png') 512 256

$visual = [System.Windows.Media.DrawingVisual]::new()
$context = $visual.RenderOpen()
Draw-Art $context 'AppIcon' 0 0 0.5
$context.Close()
Save-Png $visual (Join-Path $previews 'AppIcon.png') 256 256

$visual = [System.Windows.Media.DrawingVisual]::new()
$context = $visual.RenderOpen()
Draw-Box $context '#0B0F14' 0 0 528 400 0
for ($i = 0; $i -lt $icons.Count; $i++) {
    $x = 16 + 128 * ($i % 4)
    $y = 16 + 128 * [Math]::Floor($i / 4)
    Draw-Box $context '#151B23' $x $y 112 112 14
    Draw-Art $context "Icons/$($icons[$i])" ($x + 24) ($y + 24) 0.5
}
$context.Close()
Save-Png $visual (Join-Path $previews 'Icons.png') 528 400
