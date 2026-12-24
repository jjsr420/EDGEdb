param([string]$Library)
$ErrorActionPreference='Stop'
if ((Get-FileHash -Algorithm SHA256 -LiteralPath $Library).Hash -ne '63f26d57f0530de9c54382dbeca56ef540b289a12661a9b4e6cd621d1868a22f') {
    throw 'Unsupported RED4 schema library'
}
$assembly=[System.Reflection.Assembly]::LoadFrom($Library)
$type=$assembly.GetType('WolvenKit.RED4.TweakDB.TweakDBReader',$true)
$hashes=$type.GetField('s_recordHashes',[System.Reflection.BindingFlags]'NonPublic,Static,Public').GetValue($null)
$schema=@{}
foreach($entry in $hashes.GetEnumerator()){
    $class=$entry.Value
    $fields=@([WolvenKit.RED4.Types.RedReflection]::GetTypeInfo($class).PropertyInfos | ForEach-Object { if ($_.RedName) {$_.RedName} })
    $parents=@()
    while($class.Name -like 'gamedata*'){
        $parents+=$class.Name -replace '^gamedata|_Record$',''
        $class=$class.BaseType
    }
    $schema[$entry.Key.ToString()]=@{types=$parents;fields=$fields}
}
$schema | ConvertTo-Json -Depth 6 -Compress
