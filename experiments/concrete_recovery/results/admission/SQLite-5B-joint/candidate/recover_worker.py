"""One recovery action only. Receives no fault index or alternative channels."""
import sys, shutil, subprocess
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent/'historical'))
import ledger_service

def main():
 domain,kind,src,dst=sys.argv[1:]; src=Path(src); dst=Path(dst)
 if not src.is_dir(): return 10
 if domain=='C11':
  shutil.copyfile(src/'source.c',dst/'live.c')
  shutil.copyfile(src/'checkpoint.json',dst/'state.json')
  subprocess.run(['gcc','-std=c11','-O2','-Wall','-Wextra','-Werror',str(dst/'live.c'),'-o',str(dst/'live.exe')],check=True,capture_output=True,timeout=10)
 elif domain=='SQLite':
  files=list(src.iterdir())
  if len(files)!=1 or not files[0].is_file(): return 11
  ledger_service.restore(kind,files[0],dst/'live.db')
 else: return 12
 return 0
if __name__=='__main__': raise SystemExit(main())
