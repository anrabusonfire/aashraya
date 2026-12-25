"""File IPC daemon for the no-network parser container. No database credentials required."""
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime,timezone
from pathlib import Path

def main():
    directory=Path(os.environ.get('SCRAPER_IPC_ROOT','/ipc'));directory.mkdir(parents=True,exist_ok=True)
    archive=Path(os.environ.get('SCRAPER_ARCHIVE_ROOT','/data/scraper')).resolve()
    from .formats import check_ocr
    languages=check_ocr()
    while True:
        health=directory/'health.json';temp=directory/'health.tmp'
        temp.write_text(json.dumps({'ready':True,'languages':languages,'heartbeat':datetime.now(timezone.utc).isoformat()}),encoding='utf-8');temp.replace(health)
        for request in directory.glob('*.request.json'):
            try:
                data=json.loads(request.read_text(encoding='utf-8'));digest=data['sha256'];token=data['token']
                if not re.fullmatch('[a-f0-9]{64}',digest) or not re.fullmatch('[a-f0-9]{32}',token):raise ValueError()
                result=directory/(token+'.result.json')
                if result.exists():request.unlink();continue
                source=archive/'blobs'/digest[:2]/digest
                if not source.is_file():raise ValueError()
                try:
                    subprocess.run([sys.executable,'-m','scraper.extractors.runner','--input',str(source),'--output',str(result)],timeout=900,check=True,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                except (subprocess.SubprocessError,OSError):result.write_text(json.dumps({'error':'PARSER_TIMEOUT_OR_CRASH'}),encoding='utf-8')
                request.unlink()
            except (ValueError,KeyError,json.JSONDecodeError):request.rename(request.with_suffix('.invalid'))
        time.sleep(.5)

if __name__=='__main__':main()
