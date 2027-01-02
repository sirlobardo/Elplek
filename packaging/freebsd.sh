#!/bin/sh
# Build and try the package of pyplek for the FreeBSD where this runs, as root:
#
#     sh packaging/freebsd.sh
#
# Python, NumPy and PySide6 are those of FreeBSD, on which the package depends. The result is
# dist/pyplek-<version>-freebsd<major>.pkg.
set -eu
cd "$(dirname "$0")/.."

version=$(sed -n 's/^version = "\(.*\)"/\1/p' pyproject.toml)
major=$(uname -r | cut -d. -f1)
env ASSUME_ALWAYS_YES=yes pkg update -q
# the Python that FreeBSD builds PySide6 for, as py311
flavor=$(pkg rquery '%n' | sed -n 's/^\(py3[0-9]*\)-pyside6$/\1/p' | sort -V | tail -1)
test -n "$flavor"
number=${flavor#py3}
python=/usr/local/bin/python3.$number
pkg install -y "$flavor-pyside6" "$flavor-numpy"

stage=$PWD/build/freebsd
rm -rf "$stage"
site=$stage$("$python" -c 'import sysconfig; print(sysconfig.get_path("purelib"))')
mkdir -p "$site" "$stage/usr/local/bin" "$stage/usr/local/share/applications" \
    "$stage/usr/local/share/icons/hicolor/scalable/apps" "$stage/usr/local/share/licenses/pyplek" dist
cp -R src/elplek "$site/"
find "$site" -name __pycache__ -type d -prune -exec rm -r {} +
"$python" -m compileall -q --invalidation-mode unchecked-hash -s "$stage" "$site"
for program in "pyplek elplek.cli" "pyplek-gui elplek.gui.__main__"; do
    set -- $program
    printf '#!%s\nimport sys\n\nfrom %s import main\n\nsys.exit(main())\n' "$python" "$2" \
        > "$stage/usr/local/bin/$1"
    chmod 755 "$stage/usr/local/bin/$1"
done
mkdir "$site/pyplek-$version.dist-info"  # where pyplek finds its version
printf 'Metadata-Version: 2.1\nName: pyplek\nVersion: %s\n' "$version" \
    > "$site/pyplek-$version.dist-info/METADATA"
cp LICENSE LICENSE-STATUS.txt "$stage/usr/local/share/licenses/pyplek/"
cp src/elplek/gui/icon.svg "$stage/usr/local/share/icons/hicolor/scalable/apps/pyplek.svg"
cat > "$stage/usr/local/share/applications/pyplek.desktop" <<END
[Desktop Entry]
Type=Application
Name=pyplek
Comment=Short circuits, load flows and relays of Elplek diagrams
Exec=pyplek-gui %f
Icon=pyplek
Categories=Science;Engineering;
END

{
    cat <<END
name: pyplek
version: "$version"
origin: science/pyplek
comment: "Python port of Elplek 0.995"
desc: "Calculates short circuits, load flows and relays of Elplek diagrams."
maintainer: "https://github.com/sirlobardo/Elplek/issues"
www: "https://github.com/sirlobardo/Elplek"
prefix: /usr/local
abi: "FreeBSD:$major:*"
deps: {
END
    for package in "python3$number" "$flavor-numpy" "$flavor-pyside6"; do
        pkg query '  %n: {origin: "%o", version: "%v"}' "$package"
    done
    echo "}"
} > build/manifest
(cd "$stage" && find . -type f | sed 's/^\.//') > build/plist
rm -rf build/pkg
pkg create -M build/manifest -p build/plist -r "$stage" -o build/pkg
result=dist/pyplek-$version-freebsd$major.pkg
mv build/pkg/pyplek-*.pkg "$result"

pkg install -y "./$result"
pkg info pyplek
cd /tmp
diagram=$OLDPWD/python-port/reference-cases/sld/relay_coordination.sld
pyplek info "$diagram"
status=0
test "$(pyplek --version)" = "pyplek $version"
QT_QPA_PLATFORM=offscreen timeout 15 pyplek-gui "$diagram" || status=$?
test "$status" = 124
pkg delete -y pyplek
test ! -e /usr/local/bin/pyplek
echo "The package works."
