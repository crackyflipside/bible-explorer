#!/usr/bin/env bash
# Box test of the signed-update path in pc/BibleExplorer.ps1 with a fake install folder (no PC involved).
# Uses a pinned PowerShell 7.6.10 in tools/pwsh-test/ only to run the launcher's update code; the owner's PC runs it with Windows PowerShell 5.1.
# Cases: good zip, one byte altered, unlisted extra file, bad signature, downgrade, replay, path traversal, protected user data, key change. Prints PASS/FAIL per case.
set -uo pipefail
cd "$(dirname "$0")/.."; ROOT=$PWD; PWSH=$ROOT/tools/pwsh-test/7.6.10/pwsh
T=$(mktemp -d tmp/be-update-test.XXXX); echo "test dir $T"
pass=0; fail=0
mkfake() {  # a fake install: old app files, user data, an old private db to retire
  rm -rf "$T/inst"; mkdir -p "$T/inst"/{app/static,pc,data,data-private,updates,logs}
  echo "old server" > "$T/inst/app/server.py"; echo "old js" > "$T/inst/app/static/app.js"; echo "keep me" > "$T/inst/app/local-extra.txt"
  echo "USER CONVERSATIONS" > "$T/inst/data-private/conversations.sqlite"; echo "old onto-esv" > "$T/inst/data-private/ontology-esv.sqlite"
  echo "OLD EXE" > "$T/inst/Bible Explorer.exe"; cp pc/BibleExplorer.ps1 "$T/inst/pc/BibleExplorer.ps1"; [ -n "${1:-}" ] && echo "{\"version\": \"$1\"}" > "$T/inst/VERSION.json"; true; }
mksrc() {   # a small source tree for the packer (code + a fake private db), same layout as the project
  rm -rf "$T/src"; mkdir -p "$T/src"/{app/static,pc,data,data-private,keys-private}
  echo "new server" > "$T/src/app/server.py"; echo "new js" > "$T/src/app/static/app.js"; echo "new ai" > "$T/src/app/ai.py"
  for f in BibleExplorer.ps1 Make-Shortcut.ps1 Start-BibleExplorer.cmd Stop-BibleExplorer.cmd update-signing.pub.pem update-signing.pub.txt; do cp pc/$f "$T/src/pc/"; done
  mkdir -p "$T/src/exe-release"; echo "NEW EXE" > "$T/src/exe-release/Bible Explorer.exe"
  echo "merged esv db" > "$T/src/data-private/esv.sqlite"; echo "onto" > "$T/src/data/ontology.sqlite"
  ln -s "$ROOT/keys-private/update-signing.pem" "$T/src/keys-private/update-signing.pem"; }
pack() { bash tools/pack-pc-update.sh --root "$T/src" --out "$1" --version "$2" >/dev/null; }
run() { "$PWSH" -NoProfile -File "$T/inst/pc/BibleExplorer.ps1" update -Root "$T/inst" -NoServer > "$T/run.out" 2>&1; }
status() { python3 -c "import json;d=json.load(open('$T/inst/logs/update-status.json', encoding='utf-8-sig'));print(d['state'], '|', d['message'])" 2>/dev/null; }
check() { local name=$1 want=$2; local st; st=$(status); local okfiles=1
  if [ "$want" = rejected ]; then
    [ "$(cat $T/inst/app/server.py)" = "old server" ] || okfiles=0; [ -f "$T/inst/data-private/ontology-esv.sqlite" ] || okfiles=0
    ls "$T/inst/updates/rejected/"*.zip >/dev/null 2>&1 || okfiles=0; [ ! -f "$T/inst/updates/Bible-Explorer-update.zip" ] || okfiles=0
  else
    [ "$(cat $T/inst/app/server.py)" = "new server" ] || okfiles=0; [ ! -f "$T/inst/updates/Bible-Explorer-update.zip" ] || okfiles=0
    [ ! -f "$T/inst/data-private/ontology-esv.sqlite" ] || okfiles=0; ls "$T/inst/backups/"*/data-private/ontology-esv.sqlite >/dev/null 2>&1 || okfiles=0
    ls "$T/inst/backups/"*/app/server.py >/dev/null 2>&1 || okfiles=0; [ -f "$T/inst/VERSION.json" ] || okfiles=0
  fi
  [ "$(cat $T/inst/data-private/conversations.sqlite)" = "USER CONVERSATIONS" ] || okfiles=0
  if [[ "$st" == "$want"* ]] && [ $okfiles = 1 ]; then echo "PASS  $name  -> $st"; pass=$((pass+1)); else echo "FAIL  $name  -> status=[$st] files_ok=$okfiles"; cat "$T/run.out"; fail=$((fail+1)); fi; }
mksrc
# 1 good zip (also checks backup, retire, user data untouched, VERSION.json)
mkfake 2026.12.8.1000; pack "$T/good.zip" 2026.12.8.1300; cp "$T/good.zip" "$T/inst/updates/Bible-Explorer-update.zip"; run; check "good signed zip installs" installed
if [ "$(cat "$T/inst/Bible Explorer.exe")" = "NEW EXE" ] && [ "$(cat "$T"/inst/backups/*/"Bible Explorer.exe")" = "OLD EXE" ]; then echo "PASS  Bible Explorer.exe (name with a space) replaced and the old one backed up"; pass=$((pass+1)); else echo "FAIL  exe replace/backup"; fail=$((fail+1)); fi
[ "$(cat $T/inst/app/local-extra.txt)" = "keep me" ] && echo "      (files not in the update are left alone; backups kept: $(ls $T/inst/backups | wc -l))"
# 2 replay of the same zip after install
cp "$T/good.zip" "$T/inst/updates/Bible-Explorer-update.zip"; rm -f "$T/inst/logs/update-status.json"
python3 - "$T" <<'P'
import sys,shutil; T=sys.argv[1]   # make the install look 'old' again in its files but keep VERSION.json (= replay)
open(T+'/inst/app/server.py','w').write('old server\n'); open(T+'/inst/data-private/ontology-esv.sqlite','w').write('x')
P
run; check "replay of the installed version" rejected
# 3 downgrade
mkfake 2026.12.8.1400; cp "$T/good.zip" "$T/inst/updates/Bible-Explorer-update.zip"; run; check "downgrade (older version)" rejected
# 4 one byte altered in a file
mkfake; python3 - "$T" <<'P'
import sys,zipfile; T=sys.argv[1]
zi=zipfile.ZipFile(T+'/good.zip'); zo=zipfile.ZipFile(T+'/inst/updates/Bible-Explorer-update.zip','w',zipfile.ZIP_DEFLATED)
for i in zi.infolist():
    b=zi.read(i)
    if i.filename=='app/ai.py': b=b[:2]+bytes([b[2]^1])+b[3:]
    zo.writestr(i,b)
zo.close()
P
run; check "one byte altered in app/ai.py" rejected
# 5 unlisted extra file
mkfake; python3 - "$T" <<'P'
import sys,zipfile,shutil; T=sys.argv[1]; shutil.copy(T+'/good.zip',T+'/inst/updates/Bible-Explorer-update.zip')
z=zipfile.ZipFile(T+'/inst/updates/Bible-Explorer-update.zip','a'); z.writestr('app/evil.py','print(1)'); z.close()
P
run; check "unlisted extra file" rejected
# 6 bad signature (manifest edited, or signed by another key)
mkfake; openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:3072 -out "$T/other.pem" 2>/dev/null
python3 - "$T" <<'P'
import sys,zipfile,subprocess,json; T=sys.argv[1]
zi=zipfile.ZipFile(T+'/good.zip'); m=json.loads(zi.read('manifest.json')); m['version']='2026.12.9.1'; mj=json.dumps(m,indent=1,sort_keys=True).encode()
open(T+'/m.json','wb').write(mj); subprocess.run(['openssl','dgst','-sha256','-sign',T+'/other.pem','-out',T+'/m.sig',T+'/m.json'],check=True)
zo=zipfile.ZipFile(T+'/inst/updates/Bible-Explorer-update.zip','w',zipfile.ZIP_DEFLATED)
for i in zi.infolist():
    if i.filename=='manifest.json': zo.writestr(i,mj)
    elif i.filename=='manifest.sig': zo.writestr(i,open(T+'/m.sig','rb').read())
    else: zo.writestr(i,zi.read(i))
zo.close()
P
run; check "signature by another key (edited manifest)" rejected
mkfake; python3 - "$T" <<'P'
import sys,zipfile; T=sys.argv[1]
zi=zipfile.ZipFile(T+'/good.zip'); zo=zipfile.ZipFile(T+'/inst/updates/Bible-Explorer-update.zip','w',zipfile.ZIP_DEFLATED)
for i in zi.infolist():
    b=zi.read(i)
    if i.filename=='manifest.sig': b=b[:-1]+bytes([b[-1]^0xFF])
    zo.writestr(i,b)
zo.close()
P
run; check "corrupted signature bytes" rejected
# 7 path traversal: a correctly signed manifest that lists ../outside.txt (signed with the real key, so only the path rule can stop it)
mkfake; python3 - "$T" "$ROOT" <<'P'
import sys,zipfile,subprocess,json,hashlib; T,R=sys.argv[1],sys.argv[2]
zi=zipfile.ZipFile(T+'/good.zip'); m=json.loads(zi.read('manifest.json')); evil=b'owned'
m['files'].append({'path':'../outside.txt','sha256':hashlib.sha256(evil).hexdigest(),'size':len(evil)}); m['version']='2026.12.9.2'
mj=json.dumps(m,indent=1,sort_keys=True).encode(); open(T+'/m.json','wb').write(mj)
subprocess.run(['openssl','dgst','-sha256','-sign',R+'/keys-private/update-signing.pem','-out',T+'/m.sig',T+'/m.json'],check=True)
zo=zipfile.ZipFile(T+'/inst/updates/Bible-Explorer-update.zip','w',zipfile.ZIP_DEFLATED)
for i in zi.infolist():
    if i.filename=='manifest.json': zo.writestr('manifest.json',mj)
    elif i.filename=='manifest.sig': zo.writestr('manifest.sig',open(T+'/m.sig','rb').read())
    else: zo.writestr(i,zi.read(i))
zo.writestr('../outside.txt',evil); zo.close()
P
run; check "path traversal ../outside.txt (validly signed)" rejected; [ ! -f "$T/outside.txt" ] && echo "      (nothing written outside the install)"
# 8 protected user data in a validly signed manifest
mkfake; python3 - "$T" "$ROOT" <<'P'
import sys,zipfile,subprocess,json,hashlib; T,R=sys.argv[1],sys.argv[2]
zi=zipfile.ZipFile(T+'/good.zip'); m=json.loads(zi.read('manifest.json')); b=b'wiped'
m['files'].append({'path':'data-private/conversations.sqlite','sha256':hashlib.sha256(b).hexdigest(),'size':len(b)}); m['version']='2026.12.9.3'
mj=json.dumps(m,indent=1,sort_keys=True).encode(); open(T+'/m.json','wb').write(mj)
subprocess.run(['openssl','dgst','-sha256','-sign',R+'/keys-private/update-signing.pem','-out',T+'/m.sig',T+'/m.json'],check=True)
zo=zipfile.ZipFile(T+'/inst/updates/Bible-Explorer-update.zip','w',zipfile.ZIP_DEFLATED)
for i in zi.infolist():
    if i.filename=='manifest.json': zo.writestr('manifest.json',mj)
    elif i.filename=='manifest.sig': zo.writestr('manifest.sig',open(T+'/m.sig','rb').read())
    else: zo.writestr(i,zi.read(i))
zo.writestr('data-private/conversations.sqlite',b); zo.close()
P
run; check "overwrite of user conversations (validly signed)" rejected
# 9 key change through an update: launcher in the zip pins another key
mkfake; cp -r "$T/src" "$T/src2"; sed -i "s|^\$PinnedKeyModulus  = '.*'|\$PinnedKeyModulus  = 'AAAA'|" "$T/src2/pc/BibleExplorer.ps1"
bash tools/pack-pc-update.sh --root "$T/src2" --out "$T/inst/updates/Bible-Explorer-update.zip" --version 2026.12.9.4 >/dev/null; run; check "update that changes the pinned key" rejected
# 10 rollback: install fails midway (a target file is read-only directory clash) -> previous files restored
mkfake 2026.12.8.1000; cp "$T/good.zip" "$T/inst/updates/Bible-Explorer-update.zip"; mkdir -p "$T/inst/data/ontology.sqlite"   # a folder where a file must go -> write error
run; st=$(status); if [[ "$st" == failed* ]] && [ "$(cat $T/inst/app/server.py)" = "old server" ] && [ "$(cat $T/inst/data-private/conversations.sqlite)" = "USER CONVERSATIONS" ] && [ -f "$T/inst/data-private/ontology-esv.sqlite" ] && [ ! -f "$T/inst/app/ai.py" ]; then echo "PASS  install error rolls back  -> $st"; pass=$((pass+1)); else echo "FAIL  rollback -> [$st]"; cat "$T/run.out"; ls -R "$T/inst" | head -30; fail=$((fail+1)); fi
# 11 keep last 3 backups
mkfake 2026.12.8.1000; mkdir -p "$T/inst/backups"/{20260101-000000,20260102-000000,20260103-000000,20260104-000000}; cp "$T/good.zip" "$T/inst/updates/Bible-Explorer-update.zip"; run
n=$(ls "$T/inst/backups" | wc -l); if [ "$n" = 3 ] && [ ! -d "$T/inst/backups/20260101-000000" ]; then echo "PASS  keeps the last 3 backups"; pass=$((pass+1)); else echo "FAIL  backups kept: $n"; fail=$((fail+1)); fi
# ---- delta updates (manifest package_kind=delta + base_version); fake source adds a fake dictionary db
echo "dictionary db" > "$T/src/data/reference.sqlite"
# d1 correct base: installed == base_version -> applied
mkfake 2026.12.8.1505; cp "$T/src/pc/BibleExplorer.ps1" "$T/inst/pc/BibleExplorer.ps1"
bash tools/pack-pc-update.sh --root "$T/src" --out "$T/full2.zip" --version 2026.12.8.1505 >/dev/null
echo "new ai v2" > "$T/src/app/ai.py"
bash tools/pack-pc-update.sh --root "$T/src" --out "$T/delta.zip" --version 2026.12.9.1000 --delta-from "$T/full2.zip" | grep delta
n=$(python3 -c "import zipfile,json;print(len(json.loads(zipfile.ZipFile('$T/delta.zip').read('manifest.json'))['files']))")
cp "$T/delta.zip" "$T/inst/updates/Bible-Explorer-update.zip"; run; st=$(status)
if [[ "$st" == installed* ]] && [ "$(cat $T/inst/app/ai.py)" = "new ai v2" ] && [ "$(cat $T/inst/data-private/conversations.sqlite)" = "USER CONVERSATIONS" ] && ls "$T/inst/backups/"*/app/server.py >/dev/null 2>&1; then echo "PASS  delta with the correct base_version installs ($n files in the delta)  -> $st"; pass=$((pass+1)); else echo "FAIL  delta correct base -> [$st]"; cat "$T/run.out"; fail=$((fail+1)); fi
# d2 wrong base: installed version differs from base_version -> rejected, nothing changed
mkfake 2026.12.8.1400; cp "$T/delta.zip" "$T/inst/updates/Bible-Explorer-update.zip"; run; st=$(status)
if [[ "$st" == rejected* ]] && [[ "$st" == *"delta update for version 2026.12.8.1505"* ]] && [ "$(cat $T/inst/app/server.py)" = "old server" ] && [ ! -f "$T/inst/data/reference.sqlite" ]; then echo "PASS  delta with a wrong base_version (1400 installed, 1505 required) rejected  -> $st"; pass=$((pass+1)); else echo "FAIL  delta wrong base -> [$st]"; cat "$T/run.out"; fail=$((fail+1)); fi
# d3 newer-than-base but not base (e.g. 1600 installed): also rejected
mkfake 2026.12.8.1600; cp "$T/delta.zip" "$T/inst/updates/Bible-Explorer-update.zip"; run; st=$(status)
if [[ "$st" == rejected* ]] && [ "$(cat $T/inst/app/server.py)" = "old server" ]; then echo "PASS  delta on a different newer install (1600) rejected  -> $st"; pass=$((pass+1)); else echo "FAIL  delta different newer -> [$st]"; cat "$T/run.out"; fail=$((fail+1)); fi
# d4 delta with altered file -> rejected by the same hash check
mkfake 2026.12.8.1505; python3 - "$T" <<'P'
import sys,zipfile; T=sys.argv[1]
zi=zipfile.ZipFile(T+'/delta.zip'); zo=zipfile.ZipFile(T+'/inst/updates/Bible-Explorer-update.zip','w',zipfile.ZIP_DEFLATED)
for i in zi.infolist():
    b=zi.read(i)
    if i.filename=='app/ai.py': b=b+b'x'
    zo.writestr(i,b)
zo.close()
P
run; st=$(status)
if [[ "$st" == rejected* ]] && [ "$(cat $T/inst/app/server.py)" = "old server" ]; then echo "PASS  altered delta rejected (size/sha256)  -> $st"; pass=$((pass+1)); else echo "FAIL  altered delta -> [$st]"; cat "$T/run.out"; fail=$((fail+1)); fi
# d5 wiki cache is protected: a validly signed manifest that lists data-private/wiki-cache.sqlite is rejected
mkfake 2026.12.8.1505; python3 - "$T" "$ROOT" <<'P'
import sys,zipfile,subprocess,json,hashlib; T,R=sys.argv[1],sys.argv[2]
zi=zipfile.ZipFile(T+'/full2.zip'); m=json.loads(zi.read('manifest.json')); b=b'wiped'
m['files'].append({'path':'data-private/wiki-cache.sqlite','sha256':hashlib.sha256(b).hexdigest(),'size':len(b)}); m['version']='2026.12.9.2000'
mj=json.dumps(m,indent=1,sort_keys=True).encode(); open(T+'/m.json','wb').write(mj)
subprocess.run(['openssl','dgst','-sha256','-sign',R+'/keys-private/update-signing.pem','-out',T+'/m.sig',T+'/m.json'],check=True)
zo=zipfile.ZipFile(T+'/inst/updates/Bible-Explorer-update.zip','w',zipfile.ZIP_DEFLATED)
for i in zi.infolist():
    if i.filename=='manifest.json': zo.writestr('manifest.json',mj)
    elif i.filename=='manifest.sig': zo.writestr('manifest.sig',open(T+'/m.sig','rb').read())
    else: zo.writestr(i,zi.read(i))
zo.writestr('data-private/wiki-cache.sqlite',b); zo.close()
P
run; st=$(status)
if [[ "$st" == rejected* ]] && [[ "$st" == *"protected"* ]]; then echo "PASS  update that writes the Wikipedia cache rejected  -> $st"; pass=$((pass+1)); else echo "FAIL  wiki cache protected -> [$st]"; cat "$T/run.out"; fail=$((fail+1)); fi
echo "update.log (last case):"; tail -2 "$T/inst/logs/update.log"
echo "RESULT: $pass passed, $fail failed"; rm -rf "$T"
