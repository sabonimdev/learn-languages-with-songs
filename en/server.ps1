param([switch]$NoBrowser) # -NoBrowser: start without opening a browser tab (for tests)
$root = $PSScriptRoot
$page = Join-Path $root 'index.html'
$ver = (Get-FileHash -LiteralPath $PSCommandPath).Hash
$l = $null
foreach ($port in 47811..47830) {
  $url = "http://localhost:$port/"
  $ours = $false
  try { $ours = (Invoke-WebRequest -Uri ($url + "ping") -UseBasicParsing -TimeoutSec 2).Content -eq 'music-shelf' } catch {}
  if ($ours) {
    $v = ''
    try { $v = (Invoke-WebRequest -Uri ($url + "version") -UseBasicParsing -TimeoutSec 2).Content } catch {}
    if ($v -eq $ver) { if (-not $NoBrowser) { Start-Process $url }; exit }
    # a server started from an older copy of this script: stop it and take its port
    Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" |
      # only this very script (its full path), never another project's server.ps1
      Where-Object { $_.ProcessId -ne $PID -and $_.CommandLine -and $_.CommandLine.IndexOf($PSCommandPath, [StringComparison]::OrdinalIgnoreCase) -ge 0 } |
      ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
    Start-Sleep -Seconds 1
  }
  $try = New-Object System.Net.HttpListener
  $try.Prefixes.Add($url)
  try { $try.Start(); $l = $try; break } catch { continue }
}
if (-not $l) { Write-Host "  Could not start. Restart the computer and try again."; Read-Host; exit }
if (-not $NoBrowser) { Start-Process $url }
Write-Host ""
Write-Host "  Music is open in the browser: $url"
Write-Host "  Keep this window open while you listen. Close it and the player stops."
Write-Host ""
while ($l.IsListening) {
  $c = $l.GetContext()
  try {
    $p = $c.Request.Url.AbsolutePath
    # never cached: a new songs.js or page must show on the next reload
    $c.Response.Headers.Add('Cache-Control', 'no-store')
    if ($p -eq '/') {
      $b = [IO.File]::ReadAllBytes($page)
      $c.Response.ContentType = 'text/html; charset=utf-8'
    } elseif ($p -eq '/songs.js') {
      # the song list (const SECTIONS), kept apart from the page code
      $b = [IO.File]::ReadAllBytes((Join-Path $root 'songs.js'))
      $c.Response.ContentType = 'application/javascript; charset=utf-8'
    } elseif ($p -eq '/hidden' -or $p -eq '/notes' -or $p -eq '/tags') {
      # songs hidden with the cross button, the notes typed in the fields and the tags made from them; saved next to the page,
      # so they survive a restart even when the server comes up on another port (the browser keeps data per port)
      $hf = Join-Path $root ($p.Substring(1) + '.json')
      if ($c.Request.HttpMethod -eq 'POST') {
        # only the shelf page itself may save: another site open in the browser could otherwise send a POST here
        # and wipe the notes (a browser always sends Origin with a POST from a page)
        $origin = $c.Request.Headers['Origin']
        $body = ''
        if ($origin -eq $url.TrimEnd('/')) { $body = (New-Object IO.StreamReader($c.Request.InputStream, [Text.Encoding]::UTF8)).ReadToEnd() }
        # only a JSON object is kept, so a broken save never replaces good data
        $okJson = $body.Length -lt 1000000 -and $body.TrimStart().StartsWith('{')
        if ($okJson) { try { $null = ConvertFrom-Json $body } catch { $okJson = $false } }
        # written to a temp file first, so closing the window mid-save never leaves a cut-off file;
        # a refused, failed or too large save answers an error, so the page knows it was not kept
        if ($origin -ne $url.TrimEnd('/')) { $c.Response.StatusCode = 403 }
        elseif ($body.Length -ge 1000000) { $c.Response.StatusCode = 413 }
        elseif (-not $okJson) { $c.Response.StatusCode = 400 }
        else {
          try {
            $tmp = $hf + '.tmp'
            [IO.File]::WriteAllText($tmp, $body, (New-Object Text.UTF8Encoding($false)))
            if (Test-Path -LiteralPath $hf) { [IO.File]::Replace($tmp, $hf, [NullString]::Value) } else { [IO.File]::Move($tmp, $hf) }
          } catch { $c.Response.StatusCode = 500 }
        }
        $b = [byte[]]@()
      } else {
        $b = if (Test-Path -LiteralPath $hf) { [IO.File]::ReadAllBytes($hf) } else { [Text.Encoding]::ASCII.GetBytes('{}') }
        $c.Response.ContentType = 'application/json; charset=utf-8'
      }
    } elseif ($p -eq '/lyr') {
      # lyrics page fetched for the page's own lyrics block; only song paths of the known sites
      # src: sl = songlations.com 2012/01/28/song-slug, cc = colorcodedlyrics.com 2019/11/02/song-slug, lc = lacoccinelle.net 1431052-song-slug,
      # lb = lyricalbrazil.com 2023/10/24/song-slug, da = deandretranslated.blogspot.com 2014/11/song-slug,
      # vg = vagalume.com.br artist/song (its translation page), (none) = lyrsense.com artist/song, am = amalgama-lab.com l/artist/song
      $q = $c.Request.QueryString['p']
      $src = $c.Request.QueryString['src']
      $from = $null; $enc = [Text.Encoding]::UTF8
      if ($src -eq 'sl' -and $q -match '^\d{4}/\d{2}/\d{2}/[a-z0-9_\-]+$') { $from = "https://songlations.com/$q/" }
      elseif ($src -eq 'cc' -and $q -match '^\d{4}/\d{2}/\d{2}/[a-z0-9\-]+$') { $from = "https://colorcodedlyrics.com/$q/" }
      elseif ($src -eq 'lc' -and $q -match '^\d+-[a-z0-9\-]+$') { $from = "https://www.lacoccinelle.net/$q.html" }
      elseif ($src -eq 'lb' -and $q -match '^\d{4}/\d{2}/\d{2}/[a-z0-9\-]+$') { $from = "https://lyricalbrazil.com/$q/" }
      elseif ($src -eq 'da' -and $q -match '^\d{4}/\d{2}/[a-z0-9\-]+$') { $from = "https://deandretranslated.blogspot.com/$q.html" }
      elseif ($src -eq 'vg' -and $q -match '^[a-z0-9\-]+/[a-z0-9\-]+$') { $from = "https://www.vagalume.com.br/$q" + '-traducao.html' }
      elseif (-not $src -and $q -match '^[A-Za-z0-9_\-]+/[A-Za-z0-9_\-]+$') { $from = "https://lyrsense.com/$q" }
      elseif ($src -eq 'am' -and $q -match '^[a-z0-9]/[a-z0-9_]+/[a-z0-9_]+$') { $from = "https://www.amalgama-lab.com/songs/$q.html"; $enc = [Text.Encoding]::GetEncoding(1251) }
      if ($from) {
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        try {
          # one request at a time is served, so a hanging lyrics site must not hold the notes and tags saves for long
          $rq = [Net.HttpWebRequest]::Create($from)
          $rq.UserAgent = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/130 Safari/537.36'
          $rq.Timeout = 10000; $rq.ReadWriteTimeout = 10000
          $rs = $rq.GetResponse()
          try { $ms = New-Object IO.MemoryStream; $rs.GetResponseStream().CopyTo($ms); $raw = $ms.ToArray() } finally { $rs.Close() }
          $b = [Text.Encoding]::UTF8.GetBytes($enc.GetString($raw))
          $c.Response.ContentType = 'text/html; charset=utf-8'
        } catch { $c.Response.StatusCode = 502; $b = [byte[]]@() }
      } else { $c.Response.StatusCode = 400; $b = [Text.Encoding]::ASCII.GetBytes('bad-id') } # a path in songs.js the site does not have this form
    } elseif ($p -eq '/version') {
      $b = [Text.Encoding]::ASCII.GetBytes($ver)
      $c.Response.ContentType = 'text/plain'
    } elseif ($p -eq '/ping') {
      $b = [Text.Encoding]::ASCII.GetBytes('music-shelf')
      $c.Response.ContentType = 'text/plain'
    } else {
      $c.Response.StatusCode = 404
      $b = [byte[]]@()
    }
    $c.Response.OutputStream.Write($b, 0, $b.Length)
  } catch {} finally { $c.Response.Close() }
}
