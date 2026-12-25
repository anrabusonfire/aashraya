"""A bounded local parser process. Production invokes this inside a networkless container."""
import argparse
import json
import os
import sys
import subprocess
from pathlib import Path

def main():
    p=argparse.ArgumentParser();p.add_argument('--input',required=True);p.add_argument('--output',required=True);args=p.parse_args()
    # No parser is allowed to create a Python socket, launch a shell or access URL handlers.
    def audit(event,arguments):
        if event.startswith(('socket.','urllib.')) or event in ('os.system','os.exec'):
            raise PermissionError('Parser network/shell access prohibited.')
        if event in ('subprocess.Popen','os.posix_spawn'):
            executable=arguments[0]
            if executable is None and os.name=='nt':
                configured=os.environ.get('TESSERACT_CMD','tesseract')
                prefix=subprocess.list2cmdline([configured])
                command=arguments[1]
                if not isinstance(command,str) or not (command==prefix or command.startswith(prefix+' ')):
                    raise PermissionError('Only configured Tesseract subprocesses permitted.')
                executable=configured
            executable=str(executable).lower()
            if Path(executable).name not in ('tesseract','tesseract.exe'):raise PermissionError('Only configured Tesseract subprocesses permitted.')
    if os.name=='posix':
        import resource
        resource.setrlimit(resource.RLIMIT_AS,(1536*1024*1024,1536*1024*1024))
        resource.setrlimit(resource.RLIMIT_CPU,(850,850))
        resource.setrlimit(resource.RLIMIT_FSIZE,(100*1024*1024,100*1024*1024))
    sys.addaudithook(audit)
    from .formats import extract,ExtractionError
    try:result=extract(args.input)
    except ExtractionError as exc:result={'error':exc.code}
    except Exception as exc:result={'error':'PARSER_FAILURE','exception_type':type(exc).__name__}
    target=Path(args.output);temp=target.with_suffix('.tmp');temp.write_text(json.dumps(result,ensure_ascii=False),encoding='utf-8');temp.replace(target)

if __name__=='__main__':main()
