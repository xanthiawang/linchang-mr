#!/bin/zsh
# Compiles the SDK and its samples with Unity's own compiler, without opening the editor. A compile check only; nothing is run.
# Usage: mr_plugin/build_check.sh   (prints "compiled" lines and exits 0 when every file compiles)
S=/Applications/Unity/Hub/Editor/6000.6.0f1/Unity.app/Contents/Resources/Scripting
OUT=${TMPDIR:-/tmp}/linchang_build; mkdir -p $OUT; cd "${0:A:h}/sdk/com.linchang.sdk"
refs=(-r:$S/UnityReferenceAssemblies/unity-4.8-api/mscorlib.dll -r:$S/UnityReferenceAssemblies/unity-4.8-api/System.dll -r:$S/UnityReferenceAssemblies/unity-4.8-api/System.Core.dll -r:$S/UnityReferenceAssemblies/unity-4.8-api/Facades/netstandard.dll)
for d in $S/Managed/UnityEngine/*.dll; do refs+=(-r:$d); done
csc() { $S/MonoBleedingEdge/bin/mono $S/MonoBleedingEdge/lib/mono/4.5/csc.exe -nologo -target:library -langversion:9 -define:UNITY_6000_0_OR_NEWER -nostdlib "$@" 2>&1 | grep -v 'warning CS1701'; return ${pipestatus[1]} }
fail=0
csc -out:$OUT/Linchang.SDK.dll $refs Runtime/*.cs && echo "compiled" Runtime/*.cs || fail=1
for f in Samples~/*/*.cs; do
  extra=()
  case $f in *Pico*) [ -f ../../pico_signatures_3.4.0.cs ] || { echo "skipped $f, PICO's package is needed"; continue }; esac
  # PICO's package is not on this machine, so its sample is compiled against the signatures copied from release 3.4.0.
  case $f in *Pico*) extra=(../../pico_signatures_3.4.0.cs);; esac
  csc -out:$OUT/sample.dll $refs -r:$OUT/Linchang.SDK.dll $f $extra && echo "compiled $f${extra:+ (against copied PICO signatures)}" || fail=1
done
exit $fail
