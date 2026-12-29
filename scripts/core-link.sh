# Source after swift build. SwiftPM 6.4 defaults to Swift Build, while
# older toolchains put the module and individual objects in subfolders.
bin=$(swift build --show-bin-path)
if [[ -d "$bin/ClarifyCore.swiftmodule" && -f "$bin/libClarifyCore.a" ]]; then
    coreModules="$bin"
    coreObjects=("$bin/libClarifyCore.a")
elif [[ -d "$bin/Modules" && -d "$bin/ClarifyCore.build" ]]; then
    coreModules="$bin/Modules"
    coreObjects=("$bin"/ClarifyCore.build/*.swift.o)
else
    echo "未找到 ClarifyCore 模块和链接文件，构建位置 $bin" >&2
    exit 1
fi
