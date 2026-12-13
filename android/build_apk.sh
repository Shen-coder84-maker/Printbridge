#!/usr/bin/env bash
# PrintBridge 安卓端 APK 构建脚本（不依赖 Gradle / Android Studio）
# 需要的工具链已随工程放在 ../tools 下：JDK17 + android-sdk(build-tools 34 + platform android-34)
set -e

HERE="$(cd "$(dirname "$0")" && pwd -W)"
SDK="$HERE/../tools/android-sdk"
BT="$SDK/build-tools/34.0.0"
AJAR="$SDK/platforms/android-34/android.jar"
JDK="$HERE/../tools/jdk17/jdk-17.0.21.1+2"
JAVA="$JDK/bin/java.exe"
JAVAC="$JDK/bin/javac.exe"
KEYTOOL="$JDK/bin/keytool.exe"

SRC="$HERE/app/src/main"
OUT="$HERE/build"
DIST="$HERE/../dist"
PKG="com.printbridge.app"
VER_NAME="1.2"
VER_CODE="3"

rm -rf "$OUT"
mkdir -p "$OUT/gen" "$OUT/classes" "$OUT/dex" "$DIST"

echo "==> 1/6 编译资源 (aapt2 compile)"
"$BT/aapt2.exe" compile --dir "$SRC/res" -o "$OUT/res.zip"

echo "==> 2/6 链接资源与清单 (aapt2 link)"
"$BT/aapt2.exe" link \
    -o "$OUT/base.apk" \
    -I "$AJAR" \
    --manifest "$SRC/AndroidManifest.xml" \
    -R "$OUT/res.zip" \
    --java "$OUT/gen" \
    --min-sdk-version 21 \
    --target-sdk-version 34 \
    --version-code "$VER_CODE" \
    --version-name "$VER_NAME" \
    --auto-add-overlay

echo "==> 3/6 编译 Java 源码 (javac)"
find "$SRC/java" "$OUT/gen" -name "*.java" > "$OUT/sources.txt"
"$JAVAC" -encoding UTF-8 -source 8 -target 8 -nowarn -Xlint:-options \
    -classpath "$AJAR" \
    -d "$OUT/classes" @"$OUT/sources.txt"

echo "==> 4/6 转换为 Dex (d8)"
find "$OUT/classes" -name "*.class" > "$OUT/classes.txt"
"$JAVA" -cp "$BT/lib/d8.jar" com.android.tools.r8.D8 \
    --release --min-api 21 --lib "$AJAR" --output "$OUT/dex" @"$OUT/classes.txt"

echo "==> 5/6 打包 dex 并 zipalign"
python - "$OUT" <<'PY'
import sys, os, zipfile, shutil
out = sys.argv[1]
src = os.path.join(out, "base.apk")
dst = os.path.join(out, "unaligned.apk")
shutil.copyfile(src, dst)
with zipfile.ZipFile(dst, "a", zipfile.ZIP_DEFLATED) as z:
    z.write(os.path.join(out, "dex", "classes.dex"), "classes.dex")
print("  dex 已写入 apk")
PY
"$BT/zipalign.exe" -f -p 4 "$OUT/unaligned.apk" "$OUT/aligned.apk"

echo "==> 6/6 签名 (apksigner)"
KS="$HERE/debug.keystore"
if [ ! -f "$KS" ]; then
    echo "  生成签名密钥 debug.keystore ..."
    "$KEYTOOL" -genkeypair -keystore "$KS" -alias pb -keyalg RSA -keysize 2048 \
        -validity 10000 -storepass android -keypass android \
        -dname "CN=PrintBridge, O=PrintBridge, C=CN" >/dev/null 2>&1
fi
APK="$DIST/PrintBridge-$VER_NAME.apk"
"$JAVA" -jar "$BT/lib/apksigner.jar" sign \
    --ks "$KS" --ks-pass pass:android --key-pass pass:android \
    --v1-signing-enabled true --v2-signing-enabled true \
    --out "$APK" "$OUT/aligned.apk"
"$JAVA" -jar "$BT/lib/apksigner.jar" verify --print-certs "$APK" | head -4

echo ""
echo "✅ 构建完成：$APK"
ls -la "$APK"
