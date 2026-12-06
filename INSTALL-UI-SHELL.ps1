$ErrorActionPreference = 'Stop'

$frontend = Join-Path (Get-Location) 'frontend'

if (-not (Test-Path $frontend)) {
    throw 'frontend folder not found. Run this script from the project root.'
}

$utf8NoBom = New-Object System.Text.UTF8Encoding($false)

$updated = 0

Get-ChildItem -Path $frontend -Filter '*.html' -File | ForEach-Object {

    if ($_.Name -eq 'login.html') {
        return
    }

    $path = $_.FullName

    $content = [System.IO.File]::ReadAllText($path)

    # Add universal CSS at the end of HEAD.

    if ($content -notmatch '(?i)/assets/css/ui-shell\.css') {

        $cssTag = "`r`n<link rel=`"stylesheet`" href=`"/assets/css/ui-shell.css`">`r`n"

        $content = [regex]::Replace(
            $content,
            '(?i)</head>',
            [System.Text.RegularExpressions.MatchEvaluator]{
                param($m)
                $cssTag + $m.Value
            },
            1
        )
    }

    # Add app.js immediately after BODY opens.
    # This preserves compatibility with existing module scripts.

    if ($content -notmatch '(?i)/assets/js/app\.js') {

        $jsTag = "`r`n<script src=`"/assets/js/app.js`"></script>`r`n"

        $bodyRegex = [regex]'(?i)<body\b[^>]*>'

        $content = $bodyRegex.Replace(
            $content,
            [System.Text.RegularExpressions.MatchEvaluator]{
                param($m)
                $m.Value + $jsTag
            },
            1
        )
    }

    [System.IO.File]::WriteAllText(
        $path,
        $content,
        $utf8NoBom
    )

    $updated++
}

Write-Host "UI shell references added to $updated authenticated HTML pages." -ForegroundColor Green

Write-Host "login.html was intentionally left unchanged." -ForegroundColor Yellow