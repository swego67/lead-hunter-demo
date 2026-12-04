# Read-only diagnostic for the opt-in live test, not an application dependency.
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
$osmAddresses = @([System.Net.Dns]::GetHostAddresses('maps.mail.ru'))
$osmRoutes = @(
    foreach ($osmAddress in $osmAddresses) {
        try {
            $osmFound = @(Find-NetRoute -RemoteIPAddress $osmAddress.IPAddressToString -ErrorAction Stop)
            $osmAdapter = Get-NetAdapter -InterfaceIndex $osmFound[0].InterfaceIndex -IncludeHidden -ErrorAction Stop
            [pscustomobject]@{
                interface = $osmAdapter.Name
                hardware = [bool]$osmAdapter.HardwareInterface
                tunnel = ($osmAdapter.Name + ' ' + $osmAdapter.InterfaceDescription) -match '(?i)tun|tap|vpn|wireguard|happ|sing-box'
            }
        } catch {
            # An unroutable address family cannot carry this connection.
        }
    }
)
[pscustomobject]@{
    ordinary_route = ($osmRoutes.Count -gt 0 -and @($osmRoutes | Where-Object { -not $_.hardware -or $_.tunnel }).Count -eq 0)
    routes = $osmRoutes
} | ConvertTo-Json -Depth 4 -Compress
