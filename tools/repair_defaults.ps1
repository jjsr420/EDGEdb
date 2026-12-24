param([string]$Library)
$ErrorActionPreference='Stop'
$hash=(Get-FileHash -Algorithm SHA256 -LiteralPath $Library).Hash
if ($hash -ne '63f26d57f0530de9c54382dbeca56ef540b289a12661a9b4e6cd621d1868a22f') {
    throw 'Unrecognized RED4 library'
}
$assembly=[System.Reflection.Assembly]::LoadFrom($Library)
$defaults=@{}
foreach ($name in ($input | ConvertFrom-Json)) {
    if ($name -notmatch '^ent[a-zA-Z0-9_]+Component$') { throw "Unexpected component $name" }
    $type=$assembly.GetType("WolvenKit.RED4.Types.$name",$true)
    $object=[Activator]::CreateInstance($type)
    $defaults[$name]=@{
        mask=[string]$object.ChunkMask
        enabled=[string]$object.IsEnabled
        appearance=[string]$object.MeshAppearance
    }
}
@{sha=$hash;classes=$defaults} | ConvertTo-Json -Depth 5 -Compress
