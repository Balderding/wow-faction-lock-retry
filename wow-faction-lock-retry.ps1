# Retries WoW character creation (Finish) about every 72-93 s until the faction lock lifts.
# Usage:  powershell -ExecutionPolicy Bypass -File wow-faction-lock-retry.ps1        (keeps trying)
#         powershell -ExecutionPolicy Bypass -File wow-faction-lock-retry.ps1 once   (one try)
# Stop:   create a file named STOP next to this script, or stop the PID written in pid.txt.
# Works at any resolution: the button search boxes are fractions of WoW's window,
# and the click goes to the average position of the red pixels found in each box.

Add-Type -AssemblyName System.Windows.Forms,System.Drawing
Add-Type @'
using System;using System.Runtime.InteropServices;
public class W{
[StructLayout(LayoutKind.Sequential)]public struct R{public int l,t,r,b;}
[StructLayout(LayoutKind.Sequential)]public struct P{public int x,y;}
[DllImport("user32.dll")]public static extern bool SetForegroundWindow(IntPtr h);
[DllImport("user32.dll")]public static extern bool ShowWindow(IntPtr h,int c);
[DllImport("user32.dll")]public static extern bool SetCursorPos(int x,int y);
[DllImport("user32.dll")]public static extern void mouse_event(uint f,uint x,uint y,uint d,UIntPtr e);
[DllImport("user32.dll")]public static extern void keybd_event(byte k,byte s,uint f,UIntPtr e);
[DllImport("user32.dll")]public static extern bool SetProcessDPIAware();
[DllImport("user32.dll")]public static extern bool GetClientRect(IntPtr h,out R r);
[DllImport("user32.dll")]public static extern bool ClientToScreen(IntPtr h,ref P p);
[DllImport("kernel32.dll")]public static extern uint SetThreadExecutionState(uint f);
}
'@
# Real pixel coordinates even with Windows display scaling (125%, 150% ...).
[W]::SetProcessDPIAware() | Out-Null

function Get-Wow { Get-Process -Name Wow -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowHandle -ne 0 } | Select-Object -First 1 }
function Focus-Wow($p){ [W]::ShowWindow($p.MainWindowHandle,9)|Out-Null; [W]::SetForegroundWindow($p.MainWindowHandle)|Out-Null; Start-Sleep -Milliseconds 600 }
function Click($x,$y){ [W]::SetCursorPos($x,$y)|Out-Null; Start-Sleep -Milliseconds 150; [W]::mouse_event(2,0,0,0,[UIntPtr]::Zero); Start-Sleep -Milliseconds 80; [W]::mouse_event(4,0,0,0,[UIntPtr]::Zero) }
function Key($vk){ [W]::keybd_event($vk,0,0,[UIntPtr]::Zero); Start-Sleep -Milliseconds 60; [W]::keybd_event($vk,0,2,[UIntPtr]::Zero) }

# Where WoW's game picture is on screen, in real pixels: x,y = top-left, w,h = size.
# Works full screen, borderless or windowed, at any resolution.
# Falls back to the primary screen if the window can't be measured.
function Wow-Area($p){
  if($p){
    $r = New-Object W+R
    if([W]::GetClientRect($p.MainWindowHandle,[ref]$r) -and ($r.r - $r.l) -gt 100 -and ($r.b - $r.t) -gt 100){
      $o = New-Object W+P
      [W]::ClientToScreen($p.MainWindowHandle,[ref]$o) | Out-Null
      return @{x=$o.x; y=$o.y; w=$r.r-$r.l; h=$r.b-$r.t}
    }
  }
  $s=[System.Windows.Forms.Screen]::PrimaryScreen.Bounds
  return @{x=$s.X; y=$s.Y; w=$s.Width; h=$s.Height}
}

# Screenshot of an area (from Wow-Area), saved to $path; returns the bitmap.
function Shot($a,$path){
  $b=New-Object Drawing.Bitmap $a.w,$a.h
  $g=[Drawing.Graphics]::FromImage($b)
  $g.CopyFromScreen($a.x,$a.y,0,0,$b.Size)
  $b.Save($path); $g.Dispose(); $b
}


$dir = $PSScriptRoot
$log = "$dir/log.txt"
function Log($m){ $s="$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')  $m"; $s | Add-Content $log; $s }

# Search boxes as fractions of WoW's window (left, top, right, bottom).
# Measured at 2560x1440; WoW keeps its login/create UI in the same place relative to the window.
$BOX = @{
  okay   = @(0.4297, 0.4722, 0.5703, 0.5833)   # Okay button of the error dialog (centre)
  finish = @(0.8398, 0.9028, 1.0000, 1.0000)   # Finish button (bottom right)
  back   = @(0.0117, 0.9028, 0.1563, 1.0000)   # Back button (bottom left) = create screen is up
}
$REF_AREA = 2560 * 1440
$MIN_REF  = 150   # red samples needed to count as a button, at 2560x1440

# Red-button finder: samples every $step px inside the box, counts dark-red pixels and
# returns the count plus their average position in screen coordinates.
function FindRed($b,$a,$f,$step){
  $x0=[int]($f[0]*$a.w); $y0=[int]($f[1]*$a.h)
  $x1=[Math]::Min([int]($f[2]*$a.w),$a.w); $y1=[Math]::Min([int]($f[3]*$a.h),$a.h)
  $n=0;$sx=0;$sy=0
  for($y=$y0;$y -lt $y1;$y+=$step){ for($x=$x0;$x -lt $x1;$x+=$step){
    $c=$b.GetPixel($x,$y)
    if($c.R -gt 60 -and $c.G -lt 25 -and $c.B -lt 25){$n++;$sx+=$x;$sy+=$y}
  }}
  if($n -gt 0){ return @{n=$n; x=$a.x+[int]($sx/$n); y=$a.y+[int]($sy/$n)} } else { return @{n=0} }
}

# Sampling step and threshold scale with the window, so a button counts the same at 720p or 4K.
function Scale($a){
  $k = [Math]::Sqrt(($a.w*$a.h)/$REF_AREA)          # linear size vs 2560x1440
  $step = [Math]::Max(1,[int][Math]::Round(4*$k))    # ~same number of samples per button
  $min  = [Math]::Max(10,[int]($MIN_REF * [Math]::Pow((4*$k)/$step,2)))
  return @{step=$step; min=$min}
}

# Look at WoW: Okay button (error dialog), Finish button, Back button.
function Look($p){
  $a = Wow-Area $p
  $sc = Scale $a
  $b = Shot $a "$dir/last.png"
  $r = @{
    okay   = FindRed $b $a $BOX.okay   $sc.step
    finish = FindRed $b $a $BOX.finish $sc.step
    back   = FindRed $b $a $BOX.back   $sc.step
    min    = $sc.min
  }
  $b.Dispose(); return $r
}

function Attempt($try){
  $p = Get-Wow
  if(-not $p){ Log "WoW is not running"; return 'gone' }
  Focus-Wow $p
  $s = Look $p
  $MIN = $s.min
  if($s.okay.n -ge $MIN){ Click $s.okay.x $s.okay.y; Start-Sleep 2; $s = Look $p }   # clear leftover error
  if($s.back.n -lt $MIN){ Copy-Item "$dir/last.png" "$dir/CHECK-try$try.png"; Log "try $try : not on the create screen before clicking. Stopping. See CHECK-try$try.png"; return 'stop' }
  if($s.finish.n -lt $MIN){ Log "try $try : Finish button not found/greyed, will retry"; return 'retry' }
  Click $s.finish.x $s.finish.y
  for($w=0;$w -lt 6;$w++){
    Start-Sleep 2
    $s = Look $p
    if($s.okay.n -ge $MIN){
      Copy-Item "$dir/last.png" "$dir/lastfail.png"
      Click $s.okay.x $s.okay.y
      Log "try $try : faction locked (error shown, clicked Okay)"
      return 'locked'
    }
    if($s.back.n -lt $MIN){
      Start-Sleep 3; $s = Look $p
      if($s.back.n -lt $MIN -and $s.okay.n -lt $MIN){
        Copy-Item "$dir/last.png" "$dir/SUCCESS-try$try.png"
        Log "try $try : SUCCESS - create screen is gone, character made. Stopping. See SUCCESS-try$try.png"
        return 'success'
      }
    }
  }
  Log "try $try : no error and still on create screen after 12 s (click missed?), will retry"
  return 'retry'
}

# Dot-sourced (. .\wow-faction-lock-retry.ps1) = load the functions only, for testing.
if($MyInvocation.InvocationName -eq '.'){ return }

if($args[0] -eq 'once'){ Attempt 0 | Out-Null; exit }

[W]::SetThreadExecutionState(0x80000003) | Out-Null   # keep PC + display awake while running
$PID | Set-Content "$dir/pid.txt"
Log "started (pid $PID)"
$try = 0
while($true){
  if(Test-Path "$dir/STOP"){ Log "STOP file found, exiting"; Remove-Item "$dir/STOP"; break }
  $try++
  $r = Attempt $try
  if($r -in 'success','stop','gone'){ break }
  $wait = 60 + (Get-Random -Minimum 12 -Maximum 34)   # 72-93 s
  Log "next try in $wait s"
  for($i=0; $i -lt $wait; $i++){ if(Test-Path "$dir/STOP"){break}; Start-Sleep 1 }
}
[W]::SetThreadExecutionState(0x80000000) | Out-Null
Log "exited"
